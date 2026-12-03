"""W9 OCR/PII photo-background evaluation dataset (100 cases).

Read-only inputs:
  eval/synth/image_eval_v1_new/labels.csv (previously frozen K-MHaS/APEACH cases)
  eval/synth/photo_backgrounds_manual/{food,product,street,cafe}_01..06.jpg
  eval/synth/photo_backgrounds_manual/background_manifest.csv

Outputs are new, never overwritten:
  --preview: eval/synth/image_eval_v2_preview_r2/ (12 images, NOT an evaluation set)
  --full:    eval/synth/image_eval_v2/ (100 images, evaluate only after inspection)

Does not change the model, evaluation scripts, v1 labels, or OCR cache.
Only use source photographs after confirming the intended evaluation use is permitted.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import math
import random
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageStat

ROOT = Path(__file__).resolve().parents[2]
SOURCE_LABELS = ROOT / "eval/synth/image_eval_v1_new/labels.csv"
PHOTO_DIR = ROOT / "eval/synth/photo_backgrounds_manual"
OUTPUT_ROOT = ROOT / "eval/synth"
WIDTH, HEIGHT = 720, 1280
SEED = 42

FONT_FILES = (
    ("NanumGothic", "NanumGothic-Regular.ttf"),
    ("NanumMyeongjo", "NanumMyeongjo-Regular.ttf"),
    ("NotoSansKR", "NotoSansKR.ttf"),
    ("NanumPenScript", "NanumPenScript-Regular.ttf"),
)
PHOTO_NAMES = [
    f"{category}_{idx:02d}.jpg"
    for category in ("food", "product", "street", "cafe")
    for idx in range(1, 7)
]
# Keep synthetic contact details intact on one line. Otherwise a perfectly
# working OCR engine can appear to fail a phone-number detector because the
# image renderer artificially split the token across lines.
PII_ATOM = re.compile(
    r"(?:[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|"
    r"(?<!\d)(?:\+82[- ]?)?0?\d{1,2}[- ]?\d{3,4}[- ]?\d{4}(?!\d))"
)

EXTRA_COLS = (
    "background_source", "background_file", "text_style", "text_position",
    "requested_font_size", "render_font_size", "render_line_count",
    "generator_seed", "background_sha256", "license_status",
)


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFC", str(text))
    return "".join(text.split())


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_source() -> tuple[list[dict], list[str]]:
    if not SOURCE_LABELS.is_file():
        raise FileNotFoundError(f"원본 100개 라벨이 없습니다: {SOURCE_LABELS}")
    with SOURCE_LABELS.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = reader.fieldnames or []
        rows = list(reader)
    required = {"image", "text", "category", "harmful_gt", "pii_gt",
                "pii_subtype", "font_size", "source_dataset", "source_split"}
    if not required.issubset(fields):
        raise ValueError(f"원본 CSV 컬럼 누락: {sorted(required-set(fields))}")
    if len(rows) != 100 or any(not normalized(r["text"]) for r in rows):
        raise ValueError("원본 라벨은 유효한 텍스트 100건이어야 합니다.")
    if Counter(r["source_dataset"] for r in rows) != Counter({"K-MHaS": 50, "APEACH": 50}):
        raise ValueError("원본의 K-MHaS/APEACH 분포가 예상과 다릅니다.")
    if Counter(int(r["harmful_gt"]) for r in rows) != Counter({0: 50, 1: 50}):
        raise ValueError("원본 유해/정상 분포가 예상과 다릅니다.")
    if Counter(int(r["pii_gt"]) for r in rows) != Counter({0: 80, 1: 20}):
        raise ValueError("원본 PII 20건 분포가 예상과 다릅니다.")
    if any(r["source_split"] != "test" for r in rows):
        raise ValueError("평가 원문 중 test 이외 분할이 발견됐습니다.")
    return rows, fields


def verify_photos() -> dict[str, str]:
    manifest = PHOTO_DIR / "background_manifest.csv"
    if not manifest.is_file():
        raise FileNotFoundError(f"사진 검증표 없음: {manifest}")
    with manifest.open(encoding="utf-8-sig", newline="") as fh:
        entries = list(csv.DictReader(fh))
    if len(entries) != 24 or {x["file"] for x in entries} != set(PHOTO_NAMES):
        raise ValueError("사진 검증표가 24개 파일과 일치하지 않습니다.")
    actual = {p.name for p in PHOTO_DIR.glob("*.jpg") if p.name != "contact_sheet.jpg"}
    if actual != set(PHOTO_NAMES):
        raise ValueError(f"사진 목록 불일치: 누락={set(PHOTO_NAMES)-actual}, 추가={actual-set(PHOTO_NAMES)}")
    hashes = {}
    for entry in entries:
        name = entry["file"]
        path = PHOTO_DIR / name
        digest = sha(path)
        if digest != entry["sha256"]:
            raise ValueError(f"검증표 SHA-256 불일치: {name}")
        with Image.open(path) as img:
            img.verify()
        with Image.open(path) as img:
            if img.width < WIDTH or img.height < HEIGHT:
                raise ValueError(f"사진 해상도 부족: {name} = {img.size}")
        hashes[name] = digest
    if len(set(hashes.values())) != 24:
        raise ValueError("사진 24장 중 동일 파일이 있습니다.")
    return hashes


def installed_fonts() -> list[tuple[str, Path]]:
    root = Path.home() / ".local/share/fonts"
    fonts = []
    for name, filename in FONT_FILES:
        path = root / filename
        if not path.is_file():
            raise FileNotFoundError(f"한글 폰트 누락: {path}")
        face = ImageFont.truetype(str(path), 36)
        if bytes(face.getmask("가")) == bytes(face.getmask("나")):
            raise ValueError(f"한글 글리프 구별 실패: {filename}")
        fonts.append((name, path))
    return fonts


def build_plan(rows: list[dict], rng: random.Random) -> list[dict]:
    # Four source x binary-label strata. In the usual 25-per-cell case,
    # both source datasets and binary labels have 35 photo + 15 solid cases.
    groups: dict[tuple[str, int], list[int]] = defaultdict(list)
    for i, row in enumerate(rows):
        groups[(row["source_dataset"], int(row["harmful_gt"]))].append(i)
    photo_indices = set()
    if len(groups) == 4 and all(len(g) == 25 for g in groups.values()):
        allocation = {
            ("K-MHaS", 0): 18, ("K-MHaS", 1): 17,
            ("APEACH", 0): 17, ("APEACH", 1): 18,
        }
        for key, group in groups.items():
            photo_indices.update(rng.sample(group, allocation[key]))
    else:
        # Reproducible proportional allocation for a nonstandard cross-tab.
        counts = {key: (len(items) * 70) // 100 for key, items in groups.items()}
        remainder = 70 - sum(counts.values())
        order = sorted(groups, key=lambda k: (-(len(groups[k]) * 70) % 100, k))
        for key in order[:remainder]:
            counts[key] += 1
        for key, group in groups.items():
            photo_indices.update(rng.sample(group, counts[key]))
    if len(photo_indices) != 70:
        raise AssertionError("사진 배경 할당이 70장이 아닙니다.")

    # All 24 distinct photos appear at least twice among the 70 photo cases.
    photo_pool = PHOTO_NAMES * 2 + rng.sample(PHOTO_NAMES, 22)
    rng.shuffle(photo_pool)
    modes = ["direct"] * 30 + ["translucent"] * 25 + ["opaque"] * 15
    rng.shuffle(modes)
    photo_iter = iter(zip(photo_pool, modes))

    plan = []
    for i, row in enumerate(rows):
        record = {"index": i, "row": row, "position": ("top", "middle", "bottom")[(i * 2) % 3],
                  "font_index": i % 4, "font_size": (30, 40, 52)[i % 3]}
        if i in photo_indices:
            filename, mode = next(photo_iter)
            record.update(source="photo", background=filename, style=mode)
        else:
            record.update(source="solid", background="", style="direct")
        plan.append(record)
    if Counter(r["source"] for r in plan) != Counter({"photo": 70, "solid": 30}):
        raise AssertionError("사진/단색 분포 오류")
    return plan


def split_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
               max_width: int) -> list[str]:
    result: list[str] = []
    for paragraph in text.replace("\r\n", "\n").split("\n"):
        if not paragraph:
            result.append("")
            continue
        current = ""
        # Normal characters may wrap freely, but phone/email spans remain
        # atomic and must never split across two OCR lines.
        units = []
        cursor = 0
        for match in PII_ATOM.finditer(paragraph):
            units.extend(paragraph[cursor:match.start()])
            units.append(match.group())
            cursor = match.end()
        units.extend(paragraph[cursor:])
        for unit in units:
            candidate = current + unit
            bounds = draw.textbbox((0, 0), candidate, font=font)
            if current and bounds[2] - bounds[0] > max_width:
                result.append(current)
                current = unit
                cb = draw.textbbox((0, 0), unit, font=font)
                if cb[2] - cb[0] > max_width:
                    raise ValueError(f"단어 또는 연락처가 한 줄 폭을 초과합니다: {unit!r}")
            else:
                current = candidate
        result.append(current)
    if normalized("".join(result)) != normalized(text):
        raise AssertionError("렌더링할 문장의 글자가 원문과 다릅니다.")
    for match in PII_ATOM.finditer(text):
        if not any(match.group() in line for line in result):
            raise AssertionError(f"전화번호/이메일이 줄바꿈으로 분리됐습니다: {match.group()}")
    return result


def fit_text(draw: ImageDraw.ImageDraw, text: str, path: Path, desired: int):
    # Resize only; never drop words or truncate lines.
    for size in range(desired, 25, -1):
        face = ImageFont.truetype(str(path), size)
        lines = split_text(draw, text, face, max_width=614)
        line_h = int(math.ceil((face.getmetrics()[0] + face.getmetrics()[1]) * 1.20))
        total = line_h * len(lines)
        if total <= 760:
            return face, lines, line_h, size
    raise ValueError(f"26px에서도 문장 전체가 들어가지 않습니다: {text[:90]!r}")


def render_case(case: dict, fonts: list[tuple[str, Path]], out: Path):
    idx = case["index"]
    if case["source"] == "photo":
        with Image.open(PHOTO_DIR / case["background"]) as src:
            img = ImageOps.fit(ImageOps.exif_transpose(src).convert("RGB"), (WIDTH, HEIGHT),
                               method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    else:
        palettes = ((244, 246, 250), (249, 239, 226), (232, 244, 241),
                    (248, 235, 239), (233, 239, 254), (241, 235, 250))
        img = Image.new("RGB", (WIDTH, HEIGHT), palettes[idx % len(palettes)])
        deco = ImageDraw.Draw(img)
        accent = (205, 211, 224)
        deco.rounded_rectangle((42, 44, 678, 120), radius=26, fill=accent)
        deco.ellipse((510, 1030, 720, 1240), fill=(225, 222, 221))

    draw = ImageDraw.Draw(img)
    font_name, font_path = fonts[case["font_index"]]
    face, lines, line_h, actual_size = fit_text(draw, case["row"]["text"], font_path,
                                                case["font_size"])
    total_h = len(lines) * line_h
    height = max(140, total_h + 70)
    top_map = {"top": 175, "middle": (HEIGHT - height) // 2,
               "bottom": HEIGHT - height - 120}
    y1 = max(25, min(HEIGHT - height - 25, top_map[case["position"]]))
    x1, x2, y2 = 24, WIDTH - 24, y1 + height

    if case["style"] != "direct":
        # Overlay contains only panel graphics, no extraneous words.
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        panel = ImageDraw.Draw(layer)
        if case["style"] == "translucent":
            panel.rounded_rectangle((x1, y1, x2, y2), radius=27,
                                    fill=(16, 22, 28, 190))
        else:
            panel.rounded_rectangle((x1, y1, x2, y2), radius=27,
                                    fill=(255, 255, 255, 255))
        img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
        draw = ImageDraw.Draw(img)

    # Determine high-contrast foreground based on the actual local background.
    if case["style"] == "translucent":
        color, stroke = (255, 255, 255), (18, 18, 18)
    elif case["style"] == "opaque":
        color, stroke = (29, 34, 42), (255, 255, 255)
    else:
        # Photo-direct text remains unboxed, but adapts its foreground to each
        # line's background rather than one average across the entire panel.
        color, stroke = None, None

    baseline_y = y1 + (height - total_h) // 2
    for line in lines:
        bounds = draw.textbbox((0, 0), line or " ", font=face)
        line_width, line_height = bounds[2] - bounds[0], bounds[3] - bounds[1]
        x = (WIDTH - line_width) // 2 - bounds[0]
        y = baseline_y + (line_h - line_height) // 2 - bounds[1]
        if case["style"] == "direct":
            sy1 = max(0, int(y - 8))
            sy2 = min(HEIGHT, int(y + line_h + 8))
            sx1, sx2 = max(0, int(x - 8)), min(WIDTH, int(x + line_width + 8))
            if sy2 <= sy1 or sx2 <= sx1:
                raise AssertionError("텍스트 대비 계산 영역이 비었습니다.")
            value = ImageStat.Stat(img.crop((sx1, sy1, sx2, sy2)).convert("L")).mean[0]
            color, stroke = ((15, 21, 29), (255, 255, 255)) if value >= 148 else (
                (255, 255, 255), (11, 16, 23))
        draw.text((x, y), line, font=face, fill=color,
                  stroke_width=3 if case["style"] == "direct" else 0,
                  stroke_fill=stroke)
        baseline_y += line_h

    if img.size != (WIDTH, HEIGHT):
        raise AssertionError("이미지 출력 크기가 예상과 다릅니다.")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", compress_level=1)
    return font_name, actual_size, len(lines)


def make_sheet(rows: list[dict], folder: Path, cols: int = 2):
    # Larger visual QA sheet. The old 4-column version shrunk 30px letters
    # to ~8px and could not establish whether the full-resolution text is clear.
    cw, ch = 380, 700
    sheet = Image.new("RGB", (cw * cols, ch * math.ceil(len(rows) / cols)), "white")
    draw = ImageDraw.Draw(sheet)
    for n, row in enumerate(rows):
        x, y = (n % cols) * cw, (n // cols) * ch
        with Image.open(folder / row["image"]) as raw:
            thumb = raw.convert("RGB")
            thumb.thumbnail((355, 632))
            sheet.paste(thumb, (x + (cw - thumb.width) // 2, y))
        draw.text((x + 8, y + 644), Path(row["image"]).stem, fill=(30, 30, 30))
        draw.text((x + 8, y + 664), f'{row["background_source"]} / {row["text_style"]} / '
                  f'{row["render_font_size"]}px', fill=(35, 35, 35))
    sheet.save(folder / "contact_sheet.jpg", quality=92)


def make_text_details(rows: list[dict], folder: Path):
    # Show text at the original 720-pixel image width, cropped around the
    # overlay. These are review-only images, never used for OCR evaluation.
    fonts_by_name = dict(installed_fonts())
    cw, ch = WIDTH, 890
    sheet = Image.new("RGB", (cw * 2, ch * math.ceil(len(rows) / 2)), "white")
    draw = ImageDraw.Draw(sheet)
    for n, row in enumerate(rows):
        x, y = (n % 2) * cw, (n // 2) * ch
        font = ImageFont.truetype(str(fonts_by_name[row["font_name"]]), int(row["render_font_size"]))
        lh = int(math.ceil((font.getmetrics()[0] + font.getmetrics()[1]) * 1.20))
        total = int(row["render_line_count"]) * lh
        bh = max(140, total + 70)
        pos = row["text_position"]
        top_map = {"top": 175, "middle": (HEIGHT-bh)//2, "bottom": HEIGHT-bh-120}
        y1 = max(25, min(HEIGHT-bh-25, top_map[pos]))
        mid = y1 + bh // 2
        upper = max(0, min(HEIGHT - 850, mid - 425))
        with Image.open(folder / row["image"]) as raw:
            crop = raw.convert("RGB").crop((0, upper, WIDTH, upper + 850))
            sheet.paste(crop, (x, y))
        draw.text((x + 12, y + 858), f'{Path(row["image"]).stem} | '
                  f'{row["background_source"]}/{row["text_style"]} | '
                  f'{row["render_font_size"]}px', fill=(22, 22, 22))
    sheet.save(folder / "text_details.jpg", quality=92)


def main():
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="12 cases, inspect before --full")
    mode.add_argument("--full", action="store_true", help="all 100 cases")
    args = ap.parse_args()

    rows, fields = read_source()
    photo_hashes = verify_photos()
    fonts = installed_fonts()
    rng = random.Random(SEED)
    plan = build_plan(rows, rng)

    name = "image_eval_v2_preview_r2" if args.preview else "image_eval_v2"
    target = OUTPUT_ROOT / name
    if target.exists():
        raise SystemExit(f"안전 중단: 출력 폴더가 이미 있습니다. 덮어쓰지 않습니다: {target}")
    if args.full and not (OUTPUT_ROOT / "image_eval_v2_preview_r2/contact_sheet.jpg").is_file():
        raise SystemExit("안전 중단: 먼저 --preview 생성 및 이미지 확인이 필요합니다.")

    if args.preview:
        # Four source x harmful-label strata, 3 examples each (12 total).
        # Prefer one PII example and a mixture of photo/solid when available.
        jobs = []
        for dataset in ("K-MHaS", "APEACH"):
            for harmful in ("0", "1"):
                candidates = [
                    c for c in plan
                    if c["row"]["source_dataset"] == dataset
                    and c["row"]["harmful_gt"] == harmful
                ]
                chosen = []
                preferences = [
                    lambda c: c["row"]["pii_gt"] == "1" and c["source"] == "photo",
                    lambda c: c["source"] == "solid",
                    lambda c: c["source"] == "photo",
                ]
                for predicate in preferences:
                    next_case = next((c for c in candidates if c not in chosen and predicate(c)), None)
                    if next_case is not None:
                        chosen.append(next_case)
                for c in candidates:
                    if len(chosen) == 3:
                        break
                    if c not in chosen:
                        chosen.append(c)
                if len(chosen) != 3:
                    raise AssertionError("미리보기 3개 샘플 선정 실패")
                jobs.extend(chosen)
        jobs.sort(key=lambda c: c["index"])
    else:
        jobs = plan

    staging = target.with_name(target.name + ".building")
    if staging.exists():
        raise SystemExit(f"안전 중단: 임시 폴더가 이미 있습니다: {staging}")
    staging.mkdir(parents=True)
    output_rows = []
    try:
        for case in jobs:
            fn = f'img_{case["index"]+1:03d}.png'
            font_name, rendered_size, lines = render_case(case, fonts, staging / "images" / fn)
            row = dict(case["row"])
            row.update(image=f"images/{fn}", font_size=str(rendered_size),
                       font_name=font_name,
                       background_source=case["source"], background_file=case["background"],
                       text_style=case["style"], text_position=case["position"],
                       requested_font_size=str(case["font_size"]),
                       render_font_size=str(rendered_size), render_line_count=str(lines),
                       generator_seed=str(SEED),
                       background_sha256=photo_hashes.get(case["background"], ""),
                       license_status="evaluation-use-unverified" if case["source"] == "photo"
                                      else "programmatically-generated")
            output_rows.append(row)

        with (staging / "labels.csv").open("w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(dict.fromkeys(fields + list(EXTRA_COLS))),
                                    extrasaction="raise")
            writer.writeheader()
            writer.writerows(output_rows)
        # Every output label text and target remains identical to its input.
        for outrow, job in zip(output_rows, jobs):
            original = job["row"]
            for field in ("text", "harmful_gt", "pii_gt", "pii_subtype", "category",
                          "source_dataset", "source_split", "source_label"):
                if outrow.get(field) != original.get(field):
                    raise AssertionError(f"원본 라벨이 변경됐습니다: {field}")
            with Image.open(staging / outrow["image"]) as image:
                if image.size != (WIDTH, HEIGHT):
                    raise AssertionError("출력 이미지 크기 오류")
        make_sheet(output_rows, staging)
        if args.preview:
            make_text_details(output_rows, staging)
        staging.rename(target)
    except Exception:
        # Preserve failed build for debugging without altering prior outputs.
        raise

    print(f"✅ {'미리보기' if args.preview else '100장 전체'} 생성 완료: {len(output_rows)}장")
    print("출력:", target)
    print("원문 분포:", dict(Counter(r["source_dataset"] for r in output_rows)))
    print("유해 라벨:", dict(Counter(r["harmful_gt"] for r in output_rows)))
    print("PII 라벨:", dict(Counter(r["pii_gt"] for r in output_rows)))
    print("사진/단색:", dict(Counter(r["background_source"] for r in output_rows)))
    print("표시 스타일:", dict(Counter(r["text_style"] for r in output_rows)))
    print("폰트:", dict(Counter(r["font_name"] for r in output_rows)))
    print("미리보기:", target / "contact_sheet.jpg")
    if args.preview:
        print("원본 크기 글자 확대 검수:", target / "text_details.jpg")
        small = [(r["image"], r["render_font_size"]) for r in output_rows
                 if int(r["render_font_size"]) < 28]
        print("28px 미만 문구:", small)
    print("주의: Pexels 사진의 ML 평가 목적 사용 권한은 아직 확인되지 않았습니다.")


if __name__ == "__main__":
    main()
