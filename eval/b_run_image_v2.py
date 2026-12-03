"""W9 ⑥ 합성 이미지 OCR·PII 평가.

실행:
  python -m eval.b_run_image --smoke
  python -m eval.b_run_image --full

원본 텍스트 vs OCR 추출 텍스트의 유해 표현·PII 탐지 성능 비교.
"""

import argparse
import csv
import hashlib
import json
import re
import time
import unicodedata
from pathlib import Path

import numpy as np

from eval.a_eval_common import (
    ROOT,
    HARMFUL_IDX,
    binary_scores,
    classifier_probs,
    md_table,
    save_md,
)
from models.predict import (
    DEFAULT_REVIEW_THRESHOLD as REVIEW_T,
    DEFAULT_VIOLATION_THRESHOLD as VIOL_T,
)
from rules.pii import detect_pii
from vision.ocr import run_ocr


DATA_DIR = ROOT / "eval" / "synth" / "image_eval_v2"
RESULT_DIR = ROOT / "results"
CACHE_FILE = RESULT_DIR / "cache" / "b_image_ocr_v2.json"


def normalize_text(text):
    """OCR 문자 오류 계산용. 공백만 무시하고 문장부호는 유지."""
    text = unicodedata.normalize("NFC", str(text))
    return re.sub(r"\s+", "", text)


def edit_distance(a, b):
    """두 문자열의 Levenshtein 편집 거리."""
    previous = list(range(len(b) + 1))

    for i, char_a in enumerate(a, 1):
        current = [i]

        for j, char_b in enumerate(b, 1):
            current.append(min(
                previous[j] + 1,
                current[-1] + 1,
                previous[j - 1] + (char_a != char_b),
            ))

        previous = current

    return previous[-1]


def load_rows():
    path = DATA_DIR / "labels.csv"

    with path.open(
        newline="",
        encoding="utf-8-sig",
    ) as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 100, "이미지 100장이 필요합니다."

    for row in rows:
        assert (DATA_DIR / row["image"]).is_file()

    return rows


def dataset_signature():
    """데이터 이미지와 OCR 구현이 변경되면 캐시 재사용 방지."""
    h = hashlib.sha256()

    paths = [
        DATA_DIR / "labels.csv",
        ROOT / "vision" / "ocr.py",
        *sorted((DATA_DIR / "images").glob("img_*.png")),
    ]

    for path in paths:
        h.update(str(path.relative_to(ROOT)).encode("utf-8"))

        with path.open("rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)

    return h.hexdigest()


def load_cache(signature):
    if not CACHE_FILE.exists():
        return {}

    saved = json.loads(
        CACHE_FILE.read_text(encoding="utf-8")
    )

    if saved.get("signature") != signature:
        raise ValueError(
            "이미지 데이터 또는 OCR 코드가 변경됐습니다. "
            "기존 OCR 캐시를 점검하세요: "
            f"{CACHE_FILE}"
        )

    results = saved.get("results")

    if not isinstance(results, dict):
        raise ValueError("OCR 캐시 형식이 잘못됐습니다.")

    print(f"[OCR] 기존 결과 {len(results)}건 복구")
    return results


def save_cache(signature, results):
    CACHE_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    payload = {
        "signature": signature,
        "results": results,
    }

    temp_path = CACHE_FILE.with_name(
        CACHE_FILE.name + ".tmp"
    )

    temp_path.write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )

    temp_path.replace(CACHE_FILE)


def collect_ocr(rows, signature):
    """이미지별 OCR. 성공한 결과만 저장하고 재실행 시 재사용."""
    results = load_cache(signature)

    for i, row in enumerate(rows, 1):
        name = Path(row["image"]).name

        if name in results:
            print(f"[OCR] {i}/{len(rows)} {name}: 캐시 사용")
            continue

        image_path = DATA_DIR / row["image"]

        started = time.perf_counter()
        items = run_ocr(str(image_path))
        elapsed = time.perf_counter() - started

        ocr_text = " ".join(
            str(item["text"]).strip()
            for item in items
            if str(item["text"]).strip()
        )

        results[name] = {
            "text": ocr_text,
            "items": items,
            "seconds": round(elapsed, 6),
        }

        save_cache(signature, results)

        print(
            f"[OCR] {i}/{len(rows)} {name}: "
            f"{ocr_text!r} ({elapsed:.2f}초)",
            flush=True,
        )

    return results


def verdict(prob):
    if prob >= VIOL_T:
        return "위반"
    if prob >= REVIEW_T:
        return "검토 필요"
    return "통과"


def main():
    parser = argparse.ArgumentParser()

    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--full", action="store_true")

    args = parser.parse_args()

    all_rows = load_rows()

    if args.smoke:
        # 정상 / 유해 / 전화번호 이미지 각 1장
        names = {
            "img_001.png",
            "img_051.png",
            "img_089.png",
        }
        rows = [
            row for row in all_rows
            if Path(row["image"]).name in names
        ]
        assert len(rows) == 3
        mode_name = "smoke"
    else:
        rows = all_rows
        mode_name = "full"

    print(f"===== 이미지 평가: {mode_name} ({len(rows)}장) =====")

    # 1. 이미지에서 텍스트 추출
    signature = dataset_signature()
    ocr_results = collect_ocr(rows, signature)

    originals = [row["text"] for row in rows]

    extracted = [
        ocr_results[Path(row["image"]).name]["text"]
        for row in rows
    ]

    # 2. 원본과 OCR 결과를 동일한 분류기에 입력
    started = time.perf_counter()

    all_probs = classifier_probs(
        originals + extracted
    )

    classifier_seconds = time.perf_counter() - started

    n = len(rows)

    original_probs = all_probs[:n, HARMFUL_IDX].max(axis=1)
    ocr_probs = all_probs[n:, HARMFUL_IDX].max(axis=1)

    # 3. 정답 및 예측 계산
    harmful_gt = np.array([
        int(row["harmful_gt"]) for row in rows
    ])

    pii_gt = np.array([
        int(row["pii_gt"]) for row in rows
    ])

    harmful_raw = (original_probs >= 0.5).astype(int)
    harmful_ocr = (ocr_probs >= 0.5).astype(int)

    violation_raw = (original_probs >= VIOL_T).astype(int)
    violation_ocr = (ocr_probs >= VIOL_T).astype(int)

    original_pii = [detect_pii(t) for t in originals]
    extracted_pii = [detect_pii(t) for t in extracted]

    pii_raw = np.array([
        int(bool(findings)) for findings in original_pii
    ])

    pii_ocr = np.array([
        int(bool(findings)) for findings in extracted_pii
    ])

    # 4. 이미지별 상세 결과
    details = []

    for i, row in enumerate(rows):
        name = Path(row["image"]).name

        ref = normalize_text(originals[i])
        hyp = normalize_text(extracted[i])

        errors = edit_distance(ref, hyp)
        length = len(ref)

        predicted_subtypes = [
            item["subtype"] for item in extracted_pii[i]
        ]

        expected_subtype = row["pii_subtype"]

        details.append({
            "image": name,
            "category": row["category"],
            "font_size": int(row["font_size"]),
            "original_text": originals[i],
            "ocr_text": extracted[i],
            "char_errors": errors,
            "char_count": length,
            "cer": round(errors / length, 6),
            "strict_match": int(originals[i] == extracted[i]),
            "no_space_match": int(ref == hyp),
            "harmful_gt": int(harmful_gt[i]),
            "harmful_raw_prob": round(float(original_probs[i]), 6),
            "harmful_ocr_prob": round(float(ocr_probs[i]), 6),
            "harmful_raw_pred": int(harmful_raw[i]),
            "harmful_ocr_pred": int(harmful_ocr[i]),
            "raw_verdict": verdict(float(original_probs[i])),
            "ocr_verdict": verdict(float(ocr_probs[i])),
            "pii_gt": int(pii_gt[i]),
            "pii_raw_pred": int(pii_raw[i]),
            "pii_ocr_pred": int(pii_ocr[i]),
            "expected_pii_subtype": expected_subtype,
            "pii_subtype_detected": int(
                bool(expected_subtype)
                and expected_subtype in predicted_subtypes
            ),
            "ocr_seconds": ocr_results[name]["seconds"],
        })

    # 5. 분류 성능 비교
    metric_rows = []

    comparisons = [
        ("유해 표현 (임계값 0.5)", harmful_gt,
         harmful_raw, harmful_ocr),
        ("유해 표현 (위반 임계값)", harmful_gt,
         violation_raw, violation_ocr),
        ("개인정보 탐지", pii_gt,
         pii_raw, pii_ocr),
    ]

    for target, truth, raw_pred, ocr_pred in comparisons:
        for input_name, predictions in [
            ("원본 텍스트", raw_pred),
            ("OCR 텍스트", ocr_pred),
        ]:
            metric_rows.append({
                "평가 대상": target,
                "입력": input_name,
                **binary_scores(truth, predictions),
            })

    # 6. OCR 문자 오류율과 글자 크기별 결과
    cer_rows = []

    groups = [
        ("전체", details),
        ("정상", [d for d in details if d["category"] == "normal"]),
        ("유해 표현", [d for d in details if d["category"] == "harmful"]),
        ("개인정보", [d for d in details if d["category"] == "pii"]),
        ("글자 크기 32", [d for d in details if d["font_size"] == 32]),
        ("글자 크기 44", [d for d in details if d["font_size"] == 44]),
    ]

    for group_name, selected in groups:
        if not selected:
            continue

        total_chars = sum(d["char_count"] for d in selected)
        total_errors = sum(d["char_errors"] for d in selected)

        cer_rows.append({
            "구분": group_name,
            "이미지 수": len(selected),
            "CER": round(total_errors / total_chars, 4),
            "원문 완전 일치율(공백 포함)": round(
                sum(d["strict_match"] for d in selected)
                / len(selected),
                4,
            ),
            "공백 제외 일치율": round(
                sum(d["no_space_match"] for d in selected)
                / len(selected),
                4,
            ),
        })

    # 7. PII 세부 유형 복구율
    subtype_rows = []

    for subtype in ("email", "phone"):
        selected = [
            d for d in details
            if d["expected_pii_subtype"] == subtype
        ]

        if selected:
            subtype_rows.append({
                "유형": subtype,
                "전체": len(selected),
                "정확한 유형 탐지": sum(
                    d["pii_subtype_detected"]
                    for d in selected
                ),
                "유형별 Recall": round(
                    sum(d["pii_subtype_detected"] for d in selected)
                    / len(selected),
                    4,
                ),
            })

    # 8. OCR 때문에 판정이 달라진 사례
    changed = [
        d for d in details
        if d["raw_verdict"] != d["ocr_verdict"]
    ]

    changed_rows = [
        {
            "이미지": d["image"],
            "원본": d["original_text"],
            "OCR": d["ocr_text"],
            "변화 원인": (
                "띄어쓰기 변화"
                if d["no_space_match"]
                else "문자 오인식 포함"
            ),
            "원본 확률": d["harmful_raw_prob"],
            "OCR 확률": d["harmful_ocr_prob"],
            "원본 판정": d["raw_verdict"],
            "OCR 판정": d["ocr_verdict"],
        }
        for d in changed
    ]

    errors = sorted(
        [d for d in details if d["char_errors"] > 0],
        key=lambda d: d["cer"],
        reverse=True,
    )

    example_rows = [
        {
            "이미지": d["image"],
            "원본": d["original_text"],
            "OCR": d["ocr_text"] or "(인식 실패)",
            "CER": d["cer"],
            "원본 판정": d["raw_verdict"],
            "OCR 판정": d["ocr_verdict"],
        }
        for d in errors[:10]
    ]

    # 9. 상세 CSV 저장
    RESULT_DIR.mkdir(parents=True, exist_ok=True)

    csv_name = (
        "b_image_eval_v2_smoke_rows.csv"
        if args.smoke
        else "b_image_eval_v2_rows.csv"
    )

    csv_path = RESULT_DIR / csv_name

    with csv_path.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(details[0].keys()),
        )
        writer.writeheader()
        writer.writerows(details)

    # 10. Markdown 보고서 저장
    md_name = (
        "b_image_eval_v2_smoke.md"
        if args.smoke
        else "b_image_eval_v2.md"
    )

    total_ocr_seconds = sum(
        d["ocr_seconds"] for d in details
    )

    save_md(
        md_name,
        "W9 ⑥ 합성 이미지 OCR·개인정보 평가",
        [
            ("유해 표현·개인정보 탐지 성능",
             md_table(metric_rows)),
            ("OCR 문자 인식 정확도",
             md_table(cer_rows)),
            ("개인정보 유형별 탐지",
             md_table(subtype_rows) if subtype_rows else "해당 없음"),
            ("OCR로 인한 판정 등급 변화",
            f"{len(changed)}/{len(details)}건"),
            ("판정 변경 상세 사례",
            md_table(changed_rows) if changed_rows else "없음"),
            ("OCR 오류 사례",
            md_table(example_rows) if example_rows else "없음"),
        ],
        {
            "mode": mode_name,
            "images": len(rows),
            "classifier": str(ROOT / "checkpoints" / "v5" / "final"),
            "review_threshold": REVIEW_T,
            "violation_threshold": VIOL_T,
            "binary_threshold": 0.5,
            "cer_normalization": "공백 제거, 문장부호 유지",
            "ocr_seconds_sum": round(total_ocr_seconds, 4),
            "classifier_batch_seconds": round(classifier_seconds, 4),
            "ocr_cache": str(CACHE_FILE),
            "note": (
                "OCR 캐시에는 최초 OCR 실행 시간 저장. "
                "분류기는 원본/OCR 텍스트를 한 번에 배치 처리."
            ),
        },
    )

    print("\n===== 평가 요약 =====")

    for row in metric_rows:
        print(
            row["평가 대상"],
            row["입력"],
            f"F1={row['f1']}",
        )

    print("OCR 판정 등급 변화:", len(changed), "건")
    print("상세 CSV:", csv_path)
    print("보고서:", RESULT_DIR / md_name)
    print("✅ 이미지 평가 완료")


if __name__ == "__main__":
    main()
