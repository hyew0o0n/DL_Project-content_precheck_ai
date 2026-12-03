"""5. 근거 인용 비교: LLM만 vs LLM + RAG (W9 A)

정답셋: eval/data/rag/rag_gold.jsonl (25문항, 정답 doc_id 목록)

조건
  A. LLM만    — Gemini에게 상황만 주고 "근거 법령·정책 조항 최대 3개"를 직접 쓰게 함
  B. +RAG     — rag.search(질문, k=3) 후보를 보여주고 그중에서만 고르게 함 (llm/explain.py와 같은 방식)

지표
  - Recall@3 (B 검색 단계)   : 검색 후보 3개 안에 정답 조항이 있는 비율 (results/rag_eval.md와 같은 값이어야 함)
  - 인용 정확도             : 최종으로 인용한 조항에 정답 조항이 하나라도 있는 질문 비율
  - 지어낸 조항 수           : 실제로 존재하지 않는 법령·조항을 인용한 건수
        B: LLM이 후보 밖 doc_id를 낸 수 (코드가 버리므로 최종 출력에는 0)
        A: 자동으로는 판단 불가 → CSV의 '실존' 칸을 사람이 O/X 채점

실행 (서버)
    python -m eval.a_run_rag_cite                 # 1) LLM 호출 → results/a_rag_cite_rows.csv
    # 2) CSV를 열어 A 조건 행의 '정답(사람)' · '실존(사람)' 칸을 O/X로 채점
    python -m eval.a_run_rag_cite --score         # 3) 채점 반영해서 results/a_rag_cite.md 저장

A 조건의 자동 매칭: 법령 이름 + 조 번호가 정책 DB 조항과 같으면 그 doc_id로 매칭(auto_doc_id).
자동 매칭은 채점 도우미일 뿐이고, 최종 숫자는 사람 채점 칸이 있으면 그 값을 씀.
"""
import argparse
import csv
import json
import re
import time
from difflib import SequenceMatcher

from pydantic import BaseModel, Field

from eval.a_eval_common import RESULTS, ROOT, md_table, run_info, save_md

GOLD = ROOT / "eval" / "data" / "rag" / "rag_gold.jsonl"
KB = ROOT / "rag" / "policy_kb.jsonl"
ROWS_CSV = RESULTS / "a_rag_cite_rows.csv"
K = 3
GAP = 6.0

# ───────────── 프롬프트 ─────────────
PROMPT_LLM = """너는 광고·SNS 콘텐츠 사전 검수 도우미야.
아래 상황이 문제가 될 때 근거가 되는 한국 법령·고시·지침 또는 플랫폼(Meta·YouTube·Google 등) 정책 조항을 최대 3개 알려줘.
- doc_name: 법령·정책의 정확한 이름
- clause: 조항 (예: 제31조 제1항). 조항 번호를 모르면 정책 항목 이름
확실하지 않은 조항은 쓰지 말고, 맞는 게 없으면 빈 리스트로 둬.

상황: {q}"""

PROMPT_RAG = """너는 광고·SNS 콘텐츠 사전 검수 도우미야.
아래 상황의 근거로 실제로 맞는 조항의 doc_id만 후보 중에서 골라. 0–3개.
후보에 없는 doc_id, 후보에 없는 법령 이름은 만들지 마. 맞는 조항이 없으면 빈 리스트.

상황: {q}

[근거 후보 조항]
{cands}"""


class Cite(BaseModel):
    doc_name: str
    clause: str


class LlmOnly(BaseModel):
    citations: list[Cite] = Field(default_factory=list)


class RagPick(BaseModel):
    used_doc_ids: list[str] = Field(default_factory=list)


def _call(prompt, schema):
    from google.genai.errors import ClientError, ServerError
    from llm.client import generate
    for attempt in range(4):
        try:
            out = generate(prompt, schema=schema)
            schema(**out)
            time.sleep(GAP)
            return out
        except (ClientError, ServerError) as e:
            if getattr(e, "code", None) not in (429, 503) or attempt == 3:
                raise
            delay = 65 if e.code == 429 else 10 * (2 ** attempt)
            print(f"[rag_cite] {e.code} → {delay}초 후 재시도")
            time.sleep(delay)


# ───────────── A 조건 자동 매칭 ─────────────
def _norm(s: str) -> str:
    return re.sub(r"[\s·「」『』()\[\]]", "", s or "")


def _article(s: str) -> str:
    """'제82조의8 제1항' → '82의8' (조 번호만, 없으면 '')"""
    m = re.search(r"제?\s*(\d+)\s*조(\s*의\s*\d+)?", s or "")
    return (m.group(1) + (re.sub(r"\s", "", m.group(2)) if m.group(2) else "")) if m else ""


def _para(s: str) -> str:
    m = re.search(r"제?\s*(\d+)\s*항", s or "")
    return m.group(1) if m else ""


def auto_match(doc_name: str, clause: str, kb: list[dict]) -> str:
    """법령 이름이 비슷하고(0.75 이상 또는 포함) 조 번호가 같으면 그 doc_id. 항까지 있으면 항도 맞춰봄."""
    dn, art, para = _norm(doc_name), _article(clause), _para(clause)
    best = ""
    for r in kb:
        kn = _norm(r["doc_name"])
        name_ok = kn in dn or dn in kn or SequenceMatcher(None, dn, kn).ratio() >= 0.75
        if not name_ok:
            continue
        kart, kpara = _article(r["clause"]), _para(r["clause"])
        if not kart:                       # 플랫폼 정책 등 조 번호 없는 문서 → 이름만으로 매칭
            best = best or r["doc_id"]
            continue
        if art and art == kart:
            if para and kpara and para != kpara:
                continue
            return r["doc_id"]
    return best


# ───────────── 1) 실행 ─────────────
def run():
    from rag.search import search
    kb = [json.loads(l) for l in KB.read_text(encoding="utf-8").splitlines() if l.strip()]
    kb_by_id = {r["doc_id"]: r for r in kb}
    gold = [json.loads(l) for l in GOLD.read_text(encoding="utf-8").splitlines() if l.strip()]

    rows = []
    for g in gold:
        q, gids = g["question"], g["gold"]

        # A. LLM만
        out = _call(PROMPT_LLM.format(q=q), LlmOnly)
        for c in out["citations"][:3] or [{"doc_name": "", "clause": ""}]:
            if not c["doc_name"]:
                rows.append({"qid": g["id"], "조건": "LLM만", "질문": q, "정답": ",".join(gids),
                             "인용": "(인용 없음)", "auto_doc_id": "", "auto_정답": "", "후보 밖": "",
                             "정답(사람)": "", "실존(사람)": ""})
                continue
            did = auto_match(c["doc_name"], c["clause"], kb)
            rows.append({"qid": g["id"], "조건": "LLM만", "질문": q, "정답": ",".join(gids),
                         "인용": f'{c["doc_name"]} {c["clause"]}', "auto_doc_id": did,
                         "auto_정답": "O" if did in gids else "X", "후보 밖": "",
                         "정답(사람)": "", "실존(사람)": "O" if did else ""})

        # B. + RAG
        cands = search(q, k=K)
        cids = [c["doc_id"] for c in cands]
        lines = []
        for i, c in enumerate(cands, 1):
            r = kb_by_id.get(c["doc_id"], {})
            lines.append(f'{i}. doc_id={c["doc_id"]} | {r.get("doc_name", "")} {r.get("clause", "")}\n'
                         f'   요약: {r.get("summary", "")}\n   내용: {r.get("text", "")[:600]}')
        out = _call(PROMPT_RAG.format(q=q, cands="\n".join(lines)), RagPick)
        raw = list(dict.fromkeys(out["used_doc_ids"]))
        outside = [d for d in raw if d not in cids]
        picked = [d for d in raw if d in cids]
        recall_hit = "O" if any(d in gids for d in cids) else "X"
        for d in picked or ["(인용 없음)"]:
            r = kb_by_id.get(d, {})
            rows.append({"qid": g["id"], "조건": "+RAG", "질문": q, "정답": ",".join(gids),
                         "인용": f'{d} ({r.get("doc_name", "")} {r.get("clause", "")})' if r else d,
                         "auto_doc_id": d if r else "", "auto_정답": "O" if d in gids else "X",
                         "후보 밖": ",".join(outside), "정답(사람)": "", "실존(사람)": "O" if r else "",
                         "검색 Top3": ",".join(cids), "Recall@3 hit": recall_hit})
        print(g["id"], "LLM만/RAG 완료", "후보 밖:", outside)

    cols = ["qid", "조건", "질문", "정답", "인용", "auto_doc_id", "auto_정답", "정답(사람)", "실존(사람)",
            "후보 밖", "검색 Top3", "Recall@3 hit"]
    with ROWS_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"→ {ROWS_CSV.relative_to(ROOT)} 저장. 'LLM만' 행의 정답(사람)·실존(사람) 칸을 O/X로 채점한 뒤 --score")


# ───────────── 2) 채점 반영 ─────────────
def score():
    rows = list(csv.DictReader(ROWS_CSV.open(encoding="utf-8-sig")))
    qids = sorted({r["qid"] for r in rows})
    n = len(qids)

    def correct(r):
        h = (r.get("정답(사람)") or "").strip().upper()
        return h == "O" if h in ("O", "X") else r["auto_정답"] == "O"

    def exists(r):
        h = (r.get("실존(사람)") or "").strip().upper()
        return h != "X"          # 비어 있으면 '확인 안 됨' → 지어낸 것으로 세지 않음 (아래 미채점 수 따로 표시)

    summary, unscored = [], 0
    for cond in ["LLM만", "+RAG"]:
        rs = [r for r in rows if r["조건"] == cond]
        cites = [r for r in rs if r["인용"] != "(인용 없음)"]
        hit_q = {r["qid"] for r in cites if correct(r)}
        fake = sum(not exists(r) for r in cites)
        if cond == "LLM만":
            unscored = sum(not (r.get("실존(사람)") or "").strip() for r in cites)
        row = {"조건": cond,
               "인용 정확도": f"{len(hit_q)}/{n} = {len(hit_q) / n:.4f}",
               "인용 조항 수": len(cites),
               "그중 정답 조항": sum(correct(r) for r in cites),
               "지어낸 조항 수": fake,
               "후보 밖 doc_id (코드가 버림)": "-" if cond == "LLM만" else
               sum(len([x for x in r["후보 밖"].split(",") if x]) for r in {r["qid"]: r for r in rs}.values())}
        if cond == "+RAG":
            per_q = {r["qid"]: r.get("Recall@3 hit") for r in rs}
            hits = sum(v == "O" for v in per_q.values())
            row["Recall@3 (검색)"] = f"{hits}/{n} = {hits / n:.4f}"
        else:
            row["Recall@3 (검색)"] = "-"
        summary.append(row)

    detail = [{"qid": r["qid"], "조건": r["조건"], "정답": r["정답"], "인용": r["인용"][:60],
               "정답 여부": "O" if correct(r) else "X",
               "실존": (r.get("실존(사람)") or "?") if r["조건"] == "LLM만" else "O"}
              for r in rows]
    note = (f"- 'LLM만'의 실존(사람) 미채점 {unscored}건은 지어낸 조항으로 세지 않았음. 채점 후 다시 --score\n"
            if unscored else "")
    info = run_info(n_questions=n, k=K)
    save_md("a_rag_cite.md", "5. 근거 인용: LLM만 vs +RAG",
            [("요약", md_table(summary) + "\n" + note), ("질문별", md_table(detail))], info)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--score", action="store_true", help="채점된 CSV로 md만 다시 만들기 (API 호출 없음)")
    a = ap.parse_args()
    score() if a.score else (run(), score())
