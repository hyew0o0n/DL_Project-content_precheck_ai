"""4-1. 정상 광고 오탐 (W9 A)

data/b_normal_ads.csv 100개 (모두 정상 광고, expected_exaggeration=0)를
  - 우리 시스템: pipeline.run_pipeline(text, purpose="none")  ← 규칙 + 분류기 + RAG·LLM 전체
  - 단순 LLM:   eval/a_simple_llm.judge(text)                  ← Gemini 한 번
으로 돌려서 "정상인데 위반이라고 한 비율(오탐률)"과 "검토 필요로 넘긴 비율"을 비교.

    python -m eval.a_run_normal_ads --limit 5     # 확인
    python -m eval.a_run_normal_ads               # 100개 전체 (단순 LLM 6초 간격 → 약 10–15분)

중간에 끊겨도 results/cache/a_normal_ads_rows.jsonl 에서 이어서 함.
결과: results/a_normal_ads.md · results/a_normal_ads_rows.csv

purpose="none"으로 돌리는 이유: 브랜드 자체 광고라 협찬 표시 의무가 없음.
purpose="ad"로 넣으면 표시 문구가 없다는 이유로 100개 전부 '표시 누락 위반'이 되어 오탐 측정이 안 됨.
"""
import argparse
import csv
import json
from collections import Counter

from eval.a_eval_common import RESULTS, ROOT, md_table, run_info, save_md

DATA = ROOT / "data" / "b_normal_ads.csv"
CACHE = RESULTS / "cache" / "a_normal_ads_rows.jsonl"
ROWS_CSV = RESULTS / "a_normal_ads_rows.csv"


def ours(text: str) -> dict:
    from pipeline import run_pipeline
    res = run_pipeline(text, purpose="none")
    fs = res["findings"]
    return {"verdict": res["verdict"],
            "types": sorted({f["subtype"] for f in fs if f["verdict"] != "통과"}),
            "spans": " / ".join(f'{f["subtype"]}:{(f.get("location") or {}).get("text", "")}' for f in fs)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--gap", type=float, default=6.0, help="단순 LLM 호출 간격(초), 무료 등급 분당 제한")
    args = ap.parse_args()

    from eval.a_simple_llm import judge

    ads = list(csv.DictReader(DATA.open(encoding="utf-8-sig")))
    ads = ads[: args.limit] if args.limit else ads

    CACHE.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if CACHE.exists():
        for l in CACHE.read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                done[r["id"]] = r
        print(f"[cache] {len(done)}건 이어서")

    with CACHE.open("a", encoding="utf-8") as fp:
        for i, ad in enumerate(ads, 1):
            if ad["id"] in done:
                continue
            o = ours(ad["text"])
            s = judge(ad["text"], gap_sec=args.gap)
            r = {"id": ad["id"], "industry": ad["industry"], "text": ad["text"],
                 "ours": o["verdict"], "ours_types": ",".join(o["types"]), "ours_spans": o["spans"],
                 "llm": s["verdict"], "llm_types": ",".join(s["types"])}
            done[ad["id"]] = r
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")
            fp.flush()
            print(f'{i}/{len(ads)} {ad["id"]} 우리={r["ours"]} LLM={r["llm"]}  {ad["text"][:30]}')

    rows = [done[a["id"]] for a in ads]
    with ROWS_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    n = len(rows)

    def stat(key, tkey):
        c = Counter(r[key] for r in rows)
        types = Counter(t for r in rows if r[key] != "통과" for t in r[tkey].split(",") if t)
        return {"오탐(위반)": f'{c["위반"]}/{n}', "오탐률": round(c["위반"] / n, 4),
                "검토 필요": f'{c["검토 필요"]}/{n}', "검토 필요 비율": round(c["검토 필요"] / n, 4),
                "통과": f'{c["통과"]}/{n}',
                "걸린 유형": ", ".join(f"{t} {k}" for t, k in types.most_common()) or "-"}

    summary = [{"방법": "우리 시스템", **stat("ours", "ours_types")},
               {"방법": "단순 LLM", **stat("llm", "llm_types")}]

    by_ind = []
    for ind in sorted({r["industry"] for r in rows}):
        rs = [r for r in rows if r["industry"] == ind]
        by_ind.append({"업종": ind, "n": len(rs),
                       "우리 위반": sum(r["ours"] == "위반" for r in rs),
                       "우리 검토 필요": sum(r["ours"] == "검토 필요" for r in rs),
                       "LLM 위반": sum(r["llm"] == "위반" for r in rs),
                       "LLM 검토 필요": sum(r["llm"] == "검토 필요" for r in rs)})

    flagged = [{"id": r["id"], "문구": r["text"][:40], "우리": r["ours"], "우리 유형": r["ours_types"] or "-",
                "LLM": r["llm"], "LLM 유형": r["llm_types"] or "-"}
               for r in rows if r["ours"] != "통과" or r["llm"] != "통과"]

    info = run_info(n=n, purpose="none", data=str(DATA.relative_to(ROOT)))
    save_md("a_normal_ads.md", "4-1. 정상 광고 오탐 (우리 vs 단순 LLM)",
            [("요약", md_table(summary)), ("업종별", md_table(by_ind)),
             ("통과가 아닌 문구 (원인 확인용)", md_table(flagged))], info)


if __name__ == "__main__":
    main()
