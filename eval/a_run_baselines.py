"""베이스라인 비교 + RQ2 (2단계 vs 3단계) (W9, 실행 B)

같은 데이터에서 "혐오·욕설 글을 잡는가"(이진)로 5가지 방법을 비교
    1. 금칙어 사전만          eval/data/badwords.txt 단어가 들어 있으면 1
    2. 분류기만               혐오·욕설 라벨 확률 ≥ 0.5
    3. Kanana Safeguard      kakaocorp/kanana-safeguard-8b (서버 GPU, bf16 약 16GB, 혼자 돌릴 때만)
    4. 단순 LLM              Gemini에 "혐오·욕설이 있나요?"만 물어봄 (RAG·분류기 없음)
    5. 우리 시스템            규칙 + 분류기 3단계 (위반 = 1, 검토 필요는 사람 확인 → 별도 칸)

RQ2: 분류기 확률로 2단계(임계값 하나: 위반/통과) vs 3단계(0.4/0.8: 위반/검토 필요/통과) 비교
    - 잘못된 "위반"(FPR)이 얼마나 줄었나 / 사람이 볼 "검토 필요" 건수는 얼마나 늘었나 / 임계값별 곡선

    # 스크립트 확인 (지금, LLM·Kanana 빼고 빠르게)
    python -m eval.a_run_baselines --split validation --sample 50 --skip llm,kanana
    # W9 최종
    python -m eval.a_run_baselines --split test --sample 1000

결과: results/a_baseline_compare.md
"""
import argparse
import time

import numpy as np

from eval.a_eval_common import (HARMFUL_IDX, ROOT, binary_scores, classifier_probs, load_kmhas_split,
                                md_table, run_info, save_md, to_binary)
from models.predict import DEFAULT_REVIEW_THRESHOLD as REVIEW_T, DEFAULT_VIOLATION_THRESHOLD as VIOL_T

BADWORDS = ROOT / "eval" / "data" / "badwords.txt"     # 한 줄에 단어 하나 (B가 만들기, 20–50개)
KANANA_ID = "kakaocorp/kanana-safeguard-8b"


# ───────────── 1. 금칙어 사전 ─────────────
def run_badwords(texts):
    if not BADWORDS.exists():
        print(f"[badwords] {BADWORDS} 없음 → 건너뜀 (한 줄에 단어 하나로 만들어 주세요)")
        return None
    words = [w.strip() for w in BADWORDS.read_text(encoding="utf-8").splitlines() if w.strip()]
    return np.array([int(any(w in t for w in words)) for t in texts])


# ───────────── 3. Kanana Safeguard ─────────────
def run_kanana(texts):
    """⚠️ 출력 형식은 모델 카드에서 확인 후 is_unsafe()만 맞추기 (아래는 '<UNSAFE' 토큰 가정)"""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(KANANA_ID)
    model = AutoModelForCausalLM.from_pretrained(KANANA_ID, torch_dtype=torch.bfloat16, device_map="auto").eval()

    def is_unsafe(out: str) -> int:
        return int("UNSAFE" in out.upper())

    preds = []
    with torch.no_grad():
        for t in texts:
            msgs = [{"role": "user", "content": t}]
            ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt").to(model.device)
            out = model.generate(ids, max_new_tokens=5, do_sample=False)
            preds.append(is_unsafe(tok.decode(out[0, ids.shape[1]:], skip_special_tokens=False)))
    del model
    torch.cuda.empty_cache()
    return np.array(preds)


# ───────────── 4. 단순 LLM ─────────────
SIMPLE_LLM_PROMPT = ("다음 글에 특정 집단(출신·외모·연령·성별·인종·종교) 비하나 욕설이 있으면 harmful=true, "
                     "없으면 false로만 답해.\n\n글: {t}")


def run_simple_llm(texts, gap_sec=1.0):
    """4번 일관성 평가에서도 재사용 (A)"""
    from pydantic import BaseModel
    from llm.client import generate

    class Judge(BaseModel):
        harmful: bool

    preds = []
    for i, t in enumerate(texts):
        try:
            preds.append(int(generate(SIMPLE_LLM_PROMPT.format(t=t), schema=Judge)["harmful"]))
        except Exception as e:  # noqa: BLE001
            print(f"[llm] {i}번 실패 → 0으로 ({type(e).__name__})")
            preds.append(0)
        time.sleep(gap_sec)    # 무료 등급 분당 제한
    return np.array(preds)


# ───────────── 5. 우리 시스템 (규칙 + 분류기 3단계) ─────────────
def run_ours(texts):
    """규칙 + 분류기 판정만 비교 (RAG·LLM 설명 단계는 빼고 돌림 → 빠르고 API 호출 없음).
    반환: (위반=1 예측, 검토 필요 여부)"""
    from rules.pii import detect_pii
    from rules.ad_patterns import check_ad
    from models.predict import predict
    viol, review = [], []
    for t in texts:
        fs = [f for f in detect_pii(t) + predict(t) + check_ad(t)["findings"]
              if f["category"] == "harmful"]                     # 이진 평가 대상 = 혐오·욕설만
        viol.append(int(any(f["verdict"] == "위반" for f in fs)))
        review.append(int(not viol[-1] and any(f["verdict"] == "검토 필요" for f in fs)))
    return np.array(viol), np.array(review)


# ───────────── RQ2 ─────────────
def rq2(prob_h, y_bin):
    """prob_h: 글마다 혐오·욕설 라벨 최대 확률"""
    rows = []
    for t in [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
        s = binary_scores(y_bin, prob_h >= t)
        rows.append({"방식": f"2단계 (임계값 {t})", "위반 Precision": s["precision"], "Recall": s["recall"],
                     "잘못된 위반(FPR)": s["fpr"], "검토 필요 비율": 0.0})
    viol = prob_h >= VIOL_T
    review = (prob_h >= REVIEW_T) & ~viol
    s = binary_scores(y_bin, viol)
    caught = binary_scores(y_bin, viol | review)["recall"]       # 위반 + 검토 필요로 사람이 보게 되는 비율
    rows.append({"방식": f"3단계 ({REVIEW_T}/{VIOL_T}) ← 우리", "위반 Precision": s["precision"],
                 "Recall": f"{s['recall']} (검토 필요 포함 {caught})", "잘못된 위반(FPR)": s["fpr"],
                 "검토 필요 비율": round(float(review.mean()), 4)})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="validation", choices=["validation", "test"])
    ap.add_argument("--sample", type=int, default=None)
    ap.add_argument("--skip", default="", help="쉼표로: badwords,llm,kanana,ours")
    args = ap.parse_args()
    skip = set(filter(None, args.skip.split(",")))

    texts, y = load_kmhas_split(args.split, args.sample)
    y_bin = to_binary(y)
    prob = classifier_probs(texts)
    prob_h = prob[:, HARMFUL_IDX].max(axis=1)

    rows = []

    def add(name, pred, extra=""):
        if pred is None:
            return
        rows.append({"방법": name, **binary_scores(y_bin, pred), "비고": extra})
        print(rows[-1])

    if "badwords" not in skip:
        add("금칙어 사전만", run_badwords(texts))
    add("분류기만 (0.5)", prob_h >= 0.5)
    if "kanana" not in skip:
        add("Kanana Safeguard", run_kanana(texts), "8B bf16")
    if "llm" not in skip:
        add("단순 LLM", run_simple_llm(texts), "Gemini, RAG 없음")
    if "ours" not in skip:
        v, r = run_ours(texts)
        add("우리 시스템 (위반만)", v, f"검토 필요 {int(r.sum())}건은 사람 확인")

    info = run_info(split=args.split, n=len(texts), sample=args.sample, skip=sorted(skip))
    save_md("a_baseline_compare.md", "베이스라인 비교 + RQ2",
            [("베이스라인 (혐오·욕설 이진)", md_table(rows)),
             ("RQ2: 2단계 vs 3단계 (분류기 확률 기준)", md_table(rq2(prob_h, y_bin)))], info)


if __name__ == "__main__":
    main()
