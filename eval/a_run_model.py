"""분류 모델 버전 비교 (W9, 실행 B)

여러 체크포인트를 같은 데이터로 평가 → macro/micro F1 + 라벨별 F1 + 라벨별 혼동 행렬 + APEACH 이진 F1

    # 스크립트 확인 (지금): validation 50건
    python -m eval.a_run_model --split validation --sample 50

    # W9 최종 (한 번만): 공식 test 전체 + APEACH
    python -m eval.a_run_model --split test --apeach

결과: results/a_model_compare.md
"""
import argparse

from sklearn.metrics import multilabel_confusion_matrix

from eval.a_eval_common import (ROOT, binary_scores, classifier_probs, load_apeach, load_kmhas_split,
                                md_table, run_info, save_md, to_binary, HARMFUL_IDX)
from data.kmhas import LABEL_NAMES, LABEL_KO
from models.metrics import evaluate

# 비교할 모델 (이름 → 체크포인트). W9 최종은 v1 · v5 두 개만 (B가 수정)
MODELS = {
    "v1 KcELECTRA": ROOT / "checkpoints" / "v1" / "final",
    "v3 KcELECTRA+cw": ROOT / "checkpoints" / "v3" / "final",
    "v5 (채택)": ROOT / "checkpoints" / "v5" / "final",
}
THRESHOLD = 0.5   # 라벨 F1용 (models/metrics.evaluate 기본값과 같게)


def confusion_rows(y, pred):
    """라벨마다 TP·FP·FN·TN — 어떤 대상을 놓치거나 잘못 잡는지"""
    rows = []
    for name, ko, m in zip(LABEL_NAMES, LABEL_KO, multilabel_confusion_matrix(y, pred)):
        (tn, fp), (fn, tp) = m
        rows.append({"라벨": f"{name}({ko})", "TP": tp, "FP": fp, "FN": fn, "TN": tn})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="validation", choices=["validation", "test"])
    ap.add_argument("--sample", type=int, default=None)
    ap.add_argument("--apeach", action="store_true", help="APEACH 이진 평가도 같이")
    args = ap.parse_args()
    if args.split == "test":
        print("⚠️ 공식 test로 평가해요. W9 최종 평가 때 한 번만 쓰기로 했어요.")

    texts, y = load_kmhas_split(args.split, args.sample)
    if args.apeach:
        a_texts, a_y = load_apeach(args.sample)

    summary, per_label, sections = [], [], []
    for name, ckpt in MODELS.items():
        if not ckpt.exists():
            print(f"[skip] {name}: {ckpt} 없음")
            continue
        print(f"\n=== {name} ===")
        prob = classifier_probs(texts, ckpt)
        r = evaluate(y, prob, threshold=THRESHOLD, show=False)
        bin_pred = (prob[:, HARMFUL_IDX] >= THRESHOLD).any(axis=1)          # 혐오·욕설 라벨 하나라도 넘으면 1
        row = {"모델": name, "macro F1": round(r["macro_f1"], 4), "micro F1": round(r["micro_f1"], 4),
               "K-MHaS 이진 F1": binary_scores(to_binary(y), bin_pred)["f1"]}
        if args.apeach:
            ap_prob = classifier_probs(a_texts, ckpt)
            row["APEACH 이진 F1"] = binary_scores(a_y, (ap_prob[:, HARMFUL_IDX] >= THRESHOLD).any(1))["f1"]
        summary.append(row)
        per_label.append({"모델": name, **{k: round(v, 3) for k, v in r["per_label_f1"].items()}})
        pred = (prob >= THRESHOLD).astype(int)
        sections.append((f"{name} 라벨별 혼동 (임계값 {THRESHOLD})", md_table(confusion_rows(y, pred))))
        print(row)

    info = run_info(split=args.split, n=len(texts), sample=args.sample, threshold=THRESHOLD)
    save_md("a_model_compare.md", "분류 모델 버전 비교",
            [("요약", md_table(summary)), ("라벨별 F1", md_table(per_label))] + sections, info)


if __name__ == "__main__":
    main()
