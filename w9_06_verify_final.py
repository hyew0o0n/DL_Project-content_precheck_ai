"""W9 #6 OCR/PII evaluation: read-only input cross-check and independent metric recomputation.

Run from the remote project root: python w9_06_verify_final.py
Only writes a NEW audit file under results/eval_freeze/.
Never runs OCR, model inference, API calls, or modifies original input data.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path.cwd()
LABELS = ROOT / "eval/synth/image_eval_v2/labels.csv"
ROWS = ROOT / "results/b_image_eval_v2_rows.csv"
REPORT = ROOT / "results/b_image_eval_v2.md"
AUDIT = ROOT / "results/eval_freeze/b_image_eval_v2_audit_check.md"


def read_csv(path: Path):
    if not path.is_file():
        raise FileNotFoundError(f"필수 파일 없음: {path}")
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def require(test, message):
    if not test:
        raise AssertionError(message)


def f1_from_counts(tp, fp, fn):
    return 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0


def binary_scores(rows, source, threshold):
    c = Counter()
    for r in rows:
        y = int(r["harmful_gt"])
        v = int(float(r[f"harmful_{source}_prob"]) >= threshold)
        c["TP" if y and v else "FN" if y else "FP" if v else "TN"] += 1
    tp, fp, fn, tn = (c[k] for k in ("TP", "FP", "FN", "TN"))
    return {
        "TP": tp, "FP": fp, "FN": fn, "TN": tn,
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "f1": f1_from_counts(tp, fp, fn),
        "fpr": fp / (fp + tn) if fp + tn else 0.0,
    }


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    labels = read_csv(LABELS)
    results = read_csv(ROWS)
    require(REPORT.is_file(), f"최종 보고서 없음: {REPORT}")
    contents = REPORT.read_text(encoding="utf-8-sig")

    required_l = {"image", "text", "source_dataset", "source_split", "harmful_gt", "pii_gt", "background_source", "text_style", "font_name", "render_font_size"}
    required_r = {"image", "original_text", "ocr_text", "harmful_gt", "pii_gt", "char_errors", "char_count", "cer", "harmful_raw_prob", "harmful_ocr_prob", "harmful_raw_pred", "harmful_ocr_pred", "pii_raw_pred", "pii_ocr_pred", "expected_pii_subtype", "pii_subtype_detected", "raw_verdict", "ocr_verdict"}
    require(len(labels) == len(results) == 100, f"100장 아님: labels={len(labels)}, results={len(results)}")
    require(required_l <= set(labels[0]), f"라벨 컬럼 누락: {required_l - set(labels[0])}")
    require(required_r <= set(results[0]), f"결과 컬럼 누락: {required_r - set(results[0])}")

    label_by_name = {Path(r["image"]).name: r for r in labels}
    result_by_name = {Path(r["image"]).name: r for r in results}
    require(len(label_by_name) == len(result_by_name) == 100, "이미지 파일명 중복")
    require(set(label_by_name) == set(result_by_name), "이미지 목록 불일치")

    wrong = []
    for name in sorted(label_by_name):
        l, r = label_by_name[name], result_by_name[name]
        for left, right in (("text", "original_text"), ("harmful_gt", "harmful_gt"), ("pii_gt", "pii_gt")):
            if l[left] != r[right]:
                wrong.append(f"{name}: {left} != {right}")
        path = LABELS.parent / l["image"]
        require(path.is_file(), f"이미지 파일 없음: {path}")
    require(not wrong, f"원문/정답 불일치: {wrong[:10]}")

    require(Counter(r["source_dataset"] for r in labels) == {"K-MHaS": 50, "APEACH": 50}, "데이터셋 분포 불일치")
    require(Counter(r["harmful_gt"] for r in labels) == {"0": 50, "1": 50}, "유해/정상 분포 불일치")
    require(Counter(r["pii_gt"] for r in labels) == {"0": 80, "1": 20}, "개인정보 삽입 분포 불일치")
    require(Counter(r["harmful_gt"] for r in labels if r["pii_gt"] == "1") == {"0": 10, "1": 10}, "PII 정상/유해 10:10 분포 불일치")
    require(all(r["source_split"] == "test" for r in labels), "test 이외 데이터 포함")
    require(Counter(r["background_source"] for r in labels) == {"photo": 70, "solid": 30}, "배경 분포 불일치")
    require(Counter(r["text_style"] for r in labels) == {"direct": 60, "translucent": 25, "opaque": 15}, "표시 스타일 분포 불일치")
    require(Counter(r["font_name"] for r in labels) == {"NanumGothic": 25, "NanumMyeongjo": 25, "NotoSansKR": 25, "NanumPenScript": 25}, "폰트 분포 불일치")
    require(Counter(r["render_font_size"] for r in labels) == {"30": 34, "40": 33, "52": 33}, "폰트 크기 분포 불일치")
    require(all(int(r["pii_gt"]) == 0 or r["expected_pii_subtype"] == "phone" for r in results), "삽입 PII 유형 확인 필요")

    for r in results:
        for source in ("raw", "ocr"):
            require(int(r[f"harmful_{source}_pred"]) == int(float(r[f"harmful_{source}_prob"]) >= 0.5), f"{r['image']}: 이진 예측과 임계값 0.5 불일치")

    errors = sum(int(r["char_errors"]) for r in results)
    chars = sum(int(r["char_count"]) for r in results)
    require(chars > 0, "총 문자수 0")
    cer = errors / chars
    for r in results:
        n = int(r["char_count"])
        per_cer = int(r["char_errors"]) / n if n else 0
        require(abs(per_cer - float(r["cer"])) < 0.00011, f"{r['image']}: 이미지별 CER 불일치")

    scores = {(src, t): binary_scores(results, src, t) for src in ("raw", "ocr") for t in (0.5, 0.8)}
    expected_f1 = {("raw", .5): .8298, ("ocr", .5): .8261, ("raw", .8): .8478, ("ocr", .8): .7727}
    require(abs(cer - .2532) < .0001, f"CER 기존 보고값 불일치: {cer:.6f}")
    for key, expected in expected_f1.items():
        actual = scores[key]["f1"]
        require(abs(actual - expected) < .0001, f"F1 불일치: {key} = {actual:.6f}, 기존 {expected:.4f}")

    p = {src: Counter() for src in ("raw", "ocr")}
    for r in results:
        for src in ("raw", "ocr"):
            y, pred = int(r["pii_gt"]), int(r[f"pii_{src}_pred"])
            p[src]["TP" if y and pred else "FN" if y else "FP" if pred else "TN"] += 1
    require([p["raw"][k] for k in ("TP", "FP", "FN", "TN")] == [20, 0, 0, 80], "원문 PII 혼동행렬 불일치")
    require([p["ocr"][k] for k in ("TP", "FP", "FN", "TN")] == [17, 0, 3, 80], "OCR PII 혼동행렬 불일치")
    phone = [r for r in results if int(r["pii_gt"]) == 1]
    phone_ok = sum(int(r["pii_subtype_detected"]) for r in phone)
    require(phone_ok == 16, f"전화번호 유형 16건 불일치: {phone_ok}")
    require(len([r for r in phone if int(r["pii_ocr_pred"]) and not int(r["pii_subtype_detected"])]) == 1, "PII 유형 오인식 건수 불일치")

    changed = [r for r in results if r["raw_verdict"] != r["ocr_verdict"]]
    require(len(changed) == 15, f"판정 변경 15건 불일치: {len(changed)}")
    movements = Counter((r["raw_verdict"], r["ocr_verdict"]) for r in changed)
    require(sum(movements.values()) == 15, "판정 변화 분포 불일치")

    text = []
    text.append("# W9 ⑥ 이미지 OCR·개인정보 평가 최종 대조 검증")
    text.append("")
    text.append(f"검증 시각(UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    text.append("검증 방식: 저장된 labels.csv / rows.csv / 보고서의 정적 대조. OCR·모델·API 재실행 없음.")
    text.append("")
    text.append("## 1. 데이터 구조·기준 검증")
    text.append("- 이미지/정답 100건, 결과 100건, 파일명/원문/라벨 전건 일치: **PASS**")
    text.append("- K-MHaS 50 / APEACH 50, 정상 50 / 유해 50, 전화번호 20: **PASS**")
    text.append("- 사진 70 / 단색 30; 4폰트 각25; 스타일 60/25/15; 크기 34/33/33: **PASS**")
    text.append("- 모든 이미지 파일 존재, 원문 vs OCR 예측 확률의 0.5 임계값 대조: **PASS**")
    text.append("")
    text.append("## 2. 성능 재계산")
    text.append(f"- CER: 문자 오류 {errors} / 총 문자 {chars} = **{cer:.4f} ({cer:.2%})**")
    text.append("| 분류 | 입력 | TP | FP | FN | TN | Precision | Recall | F1 | FPR |")
    text.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for t in (.5, .8):
        for source in ("raw", "ocr"):
            s = scores[source, t]
            text.append(f"| 임계값 {t:.1f} | {source} | {s['TP']} | {s['FP']} | {s['FN']} | {s['TN']} | {s['precision']:.4f} | {s['recall']:.4f} | {s['f1']:.4f} | {s['fpr']:.4f} |")
    text.append("")
    text.append("| 개인정보(유형 무관) | TP | FP | FN | TN | F1 | Recall |")
    text.append("|---|---:|---:|---:|---:|---:|---:|")
    for source in ("raw", "ocr"):
        c = p[source]
        f1 = f1_from_counts(c['TP'], c['FP'], c['FN'])
        rec = c['TP'] / (c['TP'] + c['FN'])
        text.append(f"| {source} | {c['TP']} | {c['FP']} | {c['FN']} | {c['TN']} | {f1:.4f} | {rec:.2%} |")
    text.append(f"- 전화번호 유형 정확 탐지: **{phone_ok}/20 = {phone_ok/20:.0%}**, 전체 PII 탐지: 17/20 = 85%")
    text.append("")
    text.append("## 3. 최종 판정 변화")
    text.append(f"- 100건 중 **{len(changed)}건** 판정 등급 변경")
    for (before, after), count in sorted(movements.items()):
        text.append(f"- {before} → {after}: {count}건")
    text.append("- 유형 불일치/미탐 사례:")
    for r in phone:
        if int(r["pii_ocr_pred"]) == 0 or int(r["pii_subtype_detected"]) == 0:
            text.append(f"  - `{Path(r['image']).name}` PII={r['pii_ocr_pred']} phone={r['pii_subtype_detected']} OCR={r['ocr_text']!r}")
    text.append("")
    text.append("## 4. 조건별 분석 (CER = 문자수 가중, F1 = 0.5)")
    text.append("| 그룹 | 조건 | N | CER | 원문 F1 | OCR F1 | 전화번호 | 판정변경 |")
    text.append("|---|---|---:|---:|---:|---:|---:|---:|")
    reference_groups = {
        "background_source": {"photo": (.281, 11), "solid": (.189, 4)},
        "text_style": {"direct": (.206, 9), "opaque": (.136, 2), "translucent": (.460, 4)},
        "font_name": {"NanumGothic": (.154, 1), "NanumMyeongjo": (.172, 1), "NanumPenScript": (.408, 10), "NotoSansKR": (.255, 3)},
        "render_font_size": {"30": (.166, 6), "40": (.293, 5), "52": (.313, 4)},
        "source_dataset": {"APEACH": (.273, 9), "K-MHaS": (.233, 6)},
    }
    for field, group_name in (("background_source", "배경"), ("text_style", "표시 방식"), ("font_name", "폰트"), ("render_font_size", "크기"), ("source_dataset", "원문 데이터셋")):
        groups = defaultdict(list)
        for r in results:
            groups[label_by_name[Path(r["image"]).name][field]].append(r)
        for key, sub in sorted(groups.items()):
            subtotal = sum(int(x["char_count"]) for x in sub)
            subgroup_cer = sum(int(x["char_errors"]) for x in sub) / subtotal if subtotal else 0
            raw_f = binary_scores(sub, "raw", .5)["f1"]
            ocr_f = binary_scores(sub, "ocr", .5)["f1"]
            sub_phone = [r for r in sub if int(r["pii_gt"]) == 1]
            sub_hit = sum(int(r["pii_subtype_detected"]) for r in sub_phone)
            sub_changes = sum(r["raw_verdict"] != r["ocr_verdict"] for r in sub)
            expected_group_cer, expected_group_changes = reference_groups[field][key]
            require(abs(subgroup_cer - expected_group_cer) < .00055 and sub_changes == expected_group_changes, f"이전 조건별 분석 결과와 불일치: {field}={key}, CER={subgroup_cer:.5f}, 변경={sub_changes}")
            text.append(f"| {group_name} | {key} | {len(sub)} | {subgroup_cer:.3f} | {raw_f:.3f} | {ocr_f:.3f} | {sub_hit}/{len(sub_phone)} | {sub_changes} |")
    text.append("")
    text.append("## 5. 최종 보고서 표기 확인")
    vals = ["0.2532", "0.8298", "0.8261", "0.8478", "0.7727", "0.9189"]
    for v in vals:
        text.append(f"- 보고서에 `{v}` 표기: {'확인' if v in contents else '미발견 — 형식/반올림 확인 필요'}")
    text.append("")
    text.append("## 6. 원본 파일 SHA256")
    for f in (LABELS, ROWS, REPORT):
        text.append(f"- `{f.relative_to(ROOT)}`: `{sha256(f)}`")
    text.append("")
    text.append("## 7. 해석 범위")
    text.append("- 해당 100장은 합성 이미지이며 실제 광고 이미지 전체에 대한 일반화 성능을 의미하지 않음.")
    text.append("- 폰트/배경/문장이 완전히 통제된 요인별 실험이 아님. 하위 그룹의 상관 차이를 인과로 해석 금지.")
    text.append("- 판정 변경 15건은 반드시 오류 15건이라는 뜻이 아님.")
    text.append("- 사진 배경의 외부 제출·배포 이용 권한은 별도로 확인 필요.")
    text.append("- 현재 검증은 기존 저장 파일의 자기일관성 검증. OCR 자체의 독립적 정답 검증/실제 모델 재현은 별도.")

    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    if AUDIT.exists():
        raise FileExistsError(f"이미 감사 파일이 있어 덮어쓰지 않음: {AUDIT}")
    AUDIT.write_text("\n".join(text) + "\n", encoding="utf-8")

    print("✅ PASS: 원문/정답/이미지 100건 연동, 분포, 주요 지표, PII, 판정 변화 일치")
    print(f"CER={cer:.4f}, harmful F1(0.5)={scores['raw',.5]['f1']:.4f}→{scores['ocr',.5]['f1']:.4f}, violation F1(0.8)={scores['raw',.8]['f1']:.4f}→{scores['ocr',.8]['f1']:.4f}")
    print(f"PII=17/20, phone=16/20, verdict changes={len(changed)}/100")
    print("상세 보고서:", AUDIT.relative_to(ROOT))
    print("보고서 수치 표기 미발견:", [v for v in vals if v not in contents])


if __name__ == "__main__":
    main()
