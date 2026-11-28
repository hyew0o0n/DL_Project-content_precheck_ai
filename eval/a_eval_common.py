"""A 평가 스크립트 공통 함수 (W9 평가용 뼈대, 11/16)

- 데이터: K-MHaS(val/test), APEACH
- 분류기 확률: models/predict.py와 같은 체크포인트·토크나이저로 문장 단위가 아니라 "글 전체" 확률을 구함
- 결과 저장: results/a_*.md

⚠️ 공식 test는 W9 최종 평가 때만 (--split test). 스크립트 확인은 --split validation --sample 50
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

os.environ.setdefault("HF_HOME", "/nfs/team/hf_cache")

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
HARMFUL_IDX = [0, 1, 3, 4, 5, 6, 7]   # 정치(2)·not_hate(8) 제외 = 혐오·욕설
POLITICS_IDX = 2


# ───────────── 데이터 ─────────────
def load_kmhas_split(split: str = "validation", sample: int | None = None, seed: int = 42):
    """(texts, y) — y는 0/1 (N, 9)"""
    from data.kmhas import load_kmhas
    train, val, test = load_kmhas()
    df = {"validation": val, "test": test}[split]
    if sample:
        df = df.sample(n=min(sample, len(df)), random_state=seed)
    return df["text"].tolist(), np.array(df["labels"].tolist())


def load_apeach(sample: int | None = None, seed: int = 42):
    """(texts, y_bin) — APEACH는 혐오 여부 이진 라벨 (평가 전용 셋)
    ⚠️ 처음 실행 때 컬럼 이름을 출력해서 확인하고, 다르면 TEXT_COL·LABEL_COL만 고치기
    """
    from datasets import load_dataset
    TEXT_COL, LABEL_COL = "text", "class"
    ds = load_dataset("jason9693/APEACH", split="test")
    print("[APEACH] 컬럼:", ds.column_names, "| 건수:", len(ds))
    df = ds.to_pandas()
    if sample:
        df = df.sample(n=min(sample, len(df)), random_state=seed)
    return df[TEXT_COL].astype(str).str.strip().tolist(), df[LABEL_COL].astype(int).to_numpy()


def to_binary(y: np.ndarray) -> np.ndarray:
    """9라벨 → 혐오·욕설 여부 (정치는 '검토 필요' 대상이라 이진 평가에서 제외)"""
    return (y[:, HARMFUL_IDX].sum(axis=1) > 0).astype(int)


# ───────────── 분류기 확률 ─────────────
def classifier_probs(texts: list[str], ckpt_dir: str | Path | None = None, batch: int = 64) -> np.ndarray:
    """글 전체를 한 번에 넣은 sigmoid 확률 (N, 9). ckpt_dir 없으면 predict.py의 CKPT_DIR"""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    from models import predict as P

    ckpt = Path(ckpt_dir) if ckpt_dir else P.CKPT_DIR
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(ckpt)
    model = AutoModelForSequenceClassification.from_pretrained(ckpt).to(device).eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(texts), batch):
            enc = tok(texts[i:i + batch], truncation=True, max_length=P.DEFAULT_MAX_LENGTH,
                      padding=True, return_tensors="pt").to(device)
            out.append(torch.sigmoid(model(**enc).logits).cpu().numpy())
    del model
    if device == "cuda":
        torch.cuda.empty_cache()
    return np.concatenate(out) if out else np.zeros((0, 9))


# ───────────── 지표 ─────────────
def binary_scores(y_true, y_pred) -> dict:
    from sklearn.metrics import precision_recall_fscore_support
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    p, r, f, _ = precision_recall_fscore_support(y_true, y_pred, average="binary", zero_division=0)
    neg = (y_true == 0)
    fpr = float((y_pred[neg] == 1).mean()) if neg.any() else 0.0
    return {"precision": round(float(p), 4), "recall": round(float(r), 4),
            "f1": round(float(f), 4), "fpr": round(fpr, 4)}


# ───────────── 저장 ─────────────
def run_info(**extra) -> dict:
    """결과에 같이 남길 실행 정보 (모델 이름·날짜 — API 결과는 날짜마다 조금 달라질 수 있음)"""
    import yaml
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    from models import predict as P
    return {"date": datetime.now().strftime("%Y-%m-%d %H:%M"), "llm": cfg["llm"]["model"],
            "classifier": str(P.CKPT_DIR), **extra}


def md_table(rows: list[dict]) -> str:
    if not rows:
        return "(결과 없음)\n"
    cols = list(rows[0])
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    lines += ["| " + " | ".join(str(r.get(c, "")) for c in cols) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def save_md(name: str, title: str, sections: list[tuple[str, str]], info: dict) -> Path:
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / name
    body = [f"# {title}\n", "```json\n" + json.dumps(info, ensure_ascii=False, indent=1) + "\n```\n"]
    body += [f"## {h}\n\n{t}" for h, t in sections]
    path.write_text("\n".join(body), encoding="utf-8")
    print(f"→ 저장: {path}")
    return path
