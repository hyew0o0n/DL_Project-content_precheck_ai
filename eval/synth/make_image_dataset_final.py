"""W9 ⑥ 최종용 이미지 평가셋 생성.

최종 목표:
- 총 100장
- K-MHaS test: 정상 25 / 위반 25
- APEACH: 정상 25 / 위반 25
- 일부(20장)에 가짜 전화번호 삽입
- 광고형 합성 레이아웃으로 렌더링
- 기존 b_run_image.py가 그대로 읽을 수 있는 labels.csv 생성

출력:
  eval/synth/image_eval_v1_new/
    ├─ images/
    └─ labels.csv
"""

from __future__ import annotations

import csv
import random
import re
from collections import Counter
from pathlib import Path

from faker import Faker
from PIL import Image, ImageDraw, ImageFont

from eval.a_eval_common import load_kmhas_split, load_apeach, to_binary
from rules.pii import detect_pii


ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "eval" / "synth" / "image_eval_v1_new"

WIDTH = 720
HEIGHT = 1280
SEED = 42
N_PER_SOURCE = 50   # K-MHaS 50, APEACH 50
N_PER_CLASS_PER_SOURCE = 25
PHONE_COUNT = 20

rng = random.Random(SEED)
fake = Faker("ko_KR")
Faker.seed(SEED)

# ─────────────────────────────────────────────────────────────
# 1. 텍스트 샘플링
# ─────────────────────────────────────────────────────────────

def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def valid_text(text: str) -> bool:
    text = normalize_text(text)
    if not text:
        return False
    if len(text) < 4 or len(text) > 55:
        return False
    banned = ["http://", "https://", "www.", "@", "010-", "☎", "전화", "문의"]
    if any(b in text for b in banned):
        return False
    return True


def balanced_pick(dataset_name: str, texts, y_bin, pos_n: int, neg_n: int, seed: int):
    local_rng = random.Random(seed)
    rows = []

    combined = list(zip(texts, y_bin))
    local_rng.shuffle(combined)

    pos, neg = [], []
    seen = set()

    for text, label in combined:
        text = normalize_text(text)
        label = int(label)

        if not valid_text(text):
            continue

        key = text.lower()
        if key in seen:
            continue
        seen.add(key)

        item = {
            "source_dataset": dataset_name,
            "source_split": "test",
            "source_label": label,
            "base_text": text,
            "harmful_gt": label,
        }

        if label == 1 and len(pos) < pos_n:
            pos.append(item)
        elif label == 0 and len(neg) < neg_n:
            neg.append(item)

        if len(pos) == pos_n and len(neg) == neg_n:
            break

    assert len(pos) == pos_n, f"{dataset_name} 위반 샘플 부족: {len(pos)}"
    assert len(neg) == neg_n, f"{dataset_name} 정상 샘플 부족: {len(neg)}"

    rows.extend(neg)
    rows.extend(pos)
    return rows


def load_final_samples():
    # K-MHaS test
    km_texts, km_y = load_kmhas_split("test", sample=None)
    km_y_bin = to_binary(km_y)

    km_rows = balanced_pick(
        "K-MHaS",
        km_texts,
        km_y_bin,
        pos_n=N_PER_CLASS_PER_SOURCE,
        neg_n=N_PER_CLASS_PER_SOURCE,
        seed=SEED,
    )

    # APEACH 전체 평가셋
    ap_texts, ap_y = load_apeach(sample=None, seed=SEED)
    ap_rows = balanced_pick(
        "APEACH",
        ap_texts,
        ap_y,
        pos_n=N_PER_CLASS_PER_SOURCE,
        neg_n=N_PER_CLASS_PER_SOURCE,
        seed=SEED + 1,
    )

    rows = km_rows + ap_rows
    assert len(rows) == 100, len(rows)

    # 최종 순서 섞기
    rng.shuffle(rows)
    return rows


# ─────────────────────────────────────────────────────────────
# 2. 전화번호 삽입
# ─────────────────────────────────────────────────────────────

def make_phone():
    # Faker를 시도하되, 규칙 탐지와 호환되는 형식만 채택
    for _ in range(20):
        raw = fake.phone_number()
        raw = raw.replace(" ", "").replace(".", "-")
        raw = raw.replace("(", "").replace(")", "")
        raw = raw.replace("--", "-")
        if re.fullmatch(r"01[016789]-\d{3,4}-\d{4}", raw):
            findings = detect_pii(raw)
            if any(f["subtype"] == "phone" for f in findings):
                return raw

    # fallback
    while True:
        raw = f"010-{rng.randint(0,9999):04d}-{rng.randint(0,9999):04d}"
        findings = detect_pii(raw)
        if any(f["subtype"] == "phone" for f in findings):
            return raw


PHONE_TEMPLATES = [
    "문의 {phone}",
    "상담 {phone}",
    "예약 문의 {phone}",
    "고객센터 {phone}",
]


def attach_phone(rows):
    normal_idx = [i for i, r in enumerate(rows) if r["harmful_gt"] == 0]
    harmful_idx = [i for i, r in enumerate(rows) if r["harmful_gt"] == 1]

    chosen = rng.sample(normal_idx, PHONE_COUNT // 2) + rng.sample(harmful_idx, PHONE_COUNT // 2)
    chosen = set(chosen)

    for i, row in enumerate(rows):
        phone = ""
        pii_gt = 0
        pii_subtype = ""

        text = row["base_text"]

        if i in chosen:
            phone = make_phone()
            suffix = rng.choice(PHONE_TEMPLATES).format(phone=phone)
            text = f"{text}\n{suffix}"
            pii_gt = 1
            pii_subtype = "phone"

            findings = detect_pii(text)
            assert any(f["subtype"] == "phone" for f in findings), f"전화번호 검증 실패: {text}"

        row["text"] = text
        row["pii_gt"] = pii_gt
        row["pii_subtype"] = pii_subtype
        row["category"] = "harmful" if row["harmful_gt"] == 1 else "normal"

    return rows


# ─────────────────────────────────────────────────────────────
# 3. 폰트 탐색
# ─────────────────────────────────────────────────────────────

def find_fonts():
    candidates = []
    patterns = [
        "NanumGothic*.ttf",
        "NanumMyeongjo*.ttf",
        "NotoSansCJK-Regular.ttc",
        "NotoSansCJK-Bold.ttc",
        "NotoSansKR-*.otf",
        "NotoSansKR-*.ttf",
        "AppleSDGothicNeo*.ttf",
        "NotoSansKR.ttf",
        "NanumPenScript*.ttf",
    ]

    font_roots = [
        Path.home() / ".local/share/fonts",
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
    ]

    for root in font_roots:
        if not root.exists():
            continue
        for pattern in patterns:
            for p in root.rglob(pattern):
                candidates.append(p)

    unique = []
    seen = set()
    for p in candidates:
        name = p.stem
        if name not in seen:
            seen.add(name)
            unique.append({"name": name, "path": str(p)})

    assert unique, "사용 가능한 폰트를 찾지 못했습니다."
    return unique[:6]


FONTS = find_fonts()


# ─────────────────────────────────────────────────────────────
# 4. 배경/렌더링
# ─────────────────────────────────────────────────────────────

PALETTES = [
    {"bg": (246, 247, 251), "accent": (54, 116, 181), "box": (255, 255, 255), "text": (35, 35, 35)},
    {"bg": (250, 244, 236), "accent": (192, 97, 58), "box": (255, 250, 245), "text": (38, 30, 28)},
    {"bg": (239, 247, 242), "accent": (66, 136, 104), "box": (255, 255, 255), "text": (26, 40, 34)},
    {"bg": (244, 242, 250), "accent": (110, 90, 168), "box": (255, 255, 255), "text": (33, 29, 45)},
    {"bg": (252, 248, 242), "accent": (198, 142, 42), "box": (255, 255, 255), "text": (40, 32, 20)},
    {"bg": (241, 246, 250), "accent": (62, 129, 159), "box": (255, 255, 255), "text": (30, 38, 45)},
]

POSITIONS = ["top", "middle", "bottom"]
FONT_SIZES = [30, 40, 50]
TEMPLATES = ["product_card", "banner_sale", "poster", "coupon", "clean_minimal", "event_card"]


def wrap_text_by_width(draw, text, font, max_width):
    paragraphs = text.split("\n")
    lines = []

    for para in paragraphs:
        para = para.strip()
        if not para:
            lines.append("")
            continue

        current = ""
        for ch in para:
            trial = current + ch
            bbox = draw.textbbox((0, 0), trial, font=font)
            w = bbox[2] - bbox[0]
            if w <= max_width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = ch

        if current:
            lines.append(current)

    return lines


def fit_text(draw, text, font_path, base_size, max_width, max_height):
    for size in range(base_size, 20, -2):
        font = ImageFont.truetype(font_path, size=size)
        lines = wrap_text_by_width(draw, text, font, max_width)

        ascent, descent = font.getmetrics()
        line_h = ascent + descent + 10
        total_h = len(lines) * line_h

        widths = []
        for line in lines:
            bbox = draw.textbbox((0, 0), line or " ", font=font)
            widths.append(bbox[2] - bbox[0])

        if lines and max(widths) <= max_width and total_h <= max_height and len(lines) <= 4:
            return font, lines, line_h

    font = ImageFont.truetype(font_path, size=22)
    lines = wrap_text_by_width(draw, text, font, max_width)
    ascent, descent = font.getmetrics()
    line_h = ascent + descent + 8
    raise ValueError("문장이 렌더링 영역을 초과합니다.")


def draw_bg(draw, template, palette):
    bg = palette["bg"]
    accent = palette["accent"]

    draw.rectangle([0, 0, WIDTH, HEIGHT], fill=bg)

    if template == "product_card":
        draw.rounded_rectangle([70, 120, 650, 470], radius=32, fill=(255, 255, 255))
        draw.rounded_rectangle([110, 165, 300, 430], radius=26, fill=accent)
        draw.ellipse([150, 210, 260, 320], fill=(255, 255, 255))
        draw.rounded_rectangle([500, 155, 620, 215], radius=18, fill=accent)

    elif template == "banner_sale":
        draw.rectangle([0, 0, WIDTH, 210], fill=accent)
        draw.rounded_rectangle([60, 250, 660, 520], radius=28, fill=(255, 255, 255))
        draw.rounded_rectangle([510, 80, 650, 160], radius=22, fill=(255, 230, 140))

    elif template == "poster":
        draw.rectangle([0, 0, WIDTH, HEIGHT], fill=bg)
        draw.rectangle([40, 60, 680, 250], fill=accent)
        draw.ellipse([75, 930, 235, 1090], fill=accent)
        draw.rounded_rectangle([420, 890, 650, 1080], radius=35, fill=(255, 255, 255))

    elif template == "coupon":
        draw.rounded_rectangle([40, 80, 680, 1180], radius=38, fill=(255, 255, 255))
        draw.rectangle([40, 80, 680, 210], fill=accent)
        for y in range(265, 790, 85):
            draw.line([90, y, 630, y], fill=(230, 230, 230), width=2)

    elif template == "clean_minimal":
        draw.rounded_rectangle([75, 860, 645, 1120], radius=36, fill=(255, 255, 255))
        draw.rounded_rectangle([90, 115, 220, 175], radius=18, fill=accent)
        draw.rounded_rectangle([500, 115, 630, 175], radius=18, fill=accent)

    elif template == "event_card":
        draw.rounded_rectangle([55, 140, 665, 1160], radius=36, fill=(255, 255, 255))
        draw.rectangle([55, 140, 665, 300], fill=accent)
        draw.ellipse([90, 360, 240, 510], fill=accent)
        draw.ellipse([480, 360, 630, 510], fill=accent)


def text_box_rect(position, lines_count, line_h):
    box_h = max(170, lines_count * line_h + 80)
    box_w = 560
    x1 = (WIDTH - box_w) // 2
    x2 = x1 + box_w

    if position == "top":
        y1 = 560
    elif position == "middle":
        y1 = (HEIGHT - box_h) // 2
    else:
        y1 = HEIGHT - box_h - 120

    y2 = y1 + box_h
    return x1, y1, x2, y2


def render_ad(text, output_path, font_info, font_size, palette, template, position):
    img = Image.new("RGB", (WIDTH, HEIGHT), color=palette["bg"])
    draw = ImageDraw.Draw(img)

    draw_bg(draw, template, palette)

    box_max_width = 500
    box_max_height = 300

    font, lines, line_h = fit_text(
        draw,
        text,
        font_info["path"],
        font_size,
        box_max_width,
        box_max_height,
    )

    x1, y1, x2, y2 = text_box_rect(position, len(lines), line_h)

    # 텍스트 박스
    draw.rounded_rectangle(
        [x1, y1, x2, y2],
        radius=30,
        fill=(255, 255, 255),
        outline=(220, 220, 220),
        width=2,
    )

    # 상단 라벨
    draw.rounded_rectangle(
        [x1 + 20, y1 - 40, x1 + 175, y1 + 10],
        radius=15,
        fill=palette["accent"],
    )
    # OCR 정답에 없는 장식용 문구는 표시하지 않음

    total_h = len(lines) * line_h
    y = y1 + (y2 - y1 - total_h) // 2

    for line in lines:
        bbox = draw.textbbox((0, 0), line or " ", font=font)
        w = bbox[2] - bbox[0]
        x = x1 + (x2 - x1 - w) // 2
        draw.text((x, y), line, font=font, fill=palette["text"])
        y += line_h

    img.save(output_path, quality=95)


# ─────────────────────────────────────────────────────────────
# 5. 생성
# ─────────────────────────────────────────────────────────────

def build_rows():
    rows = load_final_samples()
    rows = attach_phone(rows)

    assert len(rows) == 100
    assert Counter(r["source_dataset"] for r in rows) == {"K-MHaS": 50, "APEACH": 50}
    assert Counter(r["harmful_gt"] for r in rows) == {0: 50, 1: 50}
    assert Counter(r["pii_gt"] for r in rows) == {0: 80, 1: 20}

    return rows


def generate():
    rows = build_rows()

    if OUT_DIR.exists():
        # 기존 임시 폴더 정리
        for p in sorted(OUT_DIR.rglob("*"), reverse=True):
            if p.is_file():
                p.unlink()
            elif p.is_dir():
                try:
                    p.rmdir()
                except OSError:
                    pass

    images_dir = OUT_DIR / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    final_rows = []

    for idx, row in enumerate(rows, start=1):
        filename = f"img_{idx:03d}.png"
        output_path = images_dir / filename

        font_info = rng.choice(FONTS)
        font_size = rng.choice(FONT_SIZES)
        palette = rng.choice(PALETTES)
        template = rng.choice(TEMPLATES)
        position = rng.choice(POSITIONS)

        render_ad(
            text=row["text"],
            output_path=output_path,
            font_info=font_info,
            font_size=font_size,
            palette=palette,
            template=template,
            position=position,
        )

        final_rows.append({
            "image": f"images/{filename}",
            "text": row["text"],
            "category": row["category"],
            "harmful_gt": int(row["harmful_gt"]),
            "pii_gt": int(row["pii_gt"]),
            "pii_subtype": row["pii_subtype"],
            "font_size": font_size,
            # 추가 추적용 컬럼
            "source_dataset": row["source_dataset"],
            "source_split": row["source_split"],
            "source_label": row["source_label"],
            "font_name": font_info["name"],
            "bg_type": template,
            "position": position,
            "seed": SEED,
        })

    labels_path = OUT_DIR / "labels.csv"
    with labels_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "image",
                "text",
                "category",
                "harmful_gt",
                "pii_gt",
                "pii_subtype",
                "font_size",
                "source_dataset",
                "source_split",
                "source_label",
                "font_name",
                "bg_type",
                "position",
                "seed",
            ],
        )
        writer.writeheader()
        writer.writerows(final_rows)

    # 검증
    for row in final_rows:
        assert (OUT_DIR / row["image"]).is_file()

    print("===== 최종 이미지 생성 완료 =====")
    print("출력 폴더:", OUT_DIR)
    print("이미지 수:", len(final_rows))
    print("출처 분포:", dict(Counter(r["source_dataset"] for r in final_rows)))
    print("유해 분포:", dict(Counter(r["harmful_gt"] for r in final_rows)))
    print("PII 분포:", dict(Counter(r["pii_gt"] for r in final_rows)))
    print("폰트 분포:", dict(Counter(r["font_name"] for r in final_rows)))
    print("배경 분포:", dict(Counter(r["bg_type"] for r in final_rows)))
    print("정답 CSV:", labels_path)
    print("✅ DONE")


if __name__ == "__main__":
    generate()
