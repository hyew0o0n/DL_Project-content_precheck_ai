"""4-2. 일관성 실험 (W9 A) — 우리 시스템 vs 단순 LLM

1) 반복: 같은 글을 N번(기본 5) 돌렸을 때 판정이 그대로인가
2) 변형: 표현만 바꾼 글(띄어쓰기·난독화)에서도 원문과 같은 판정인가

입력: eval/data/consistency.jsonl — 원문 20개 + 변형 20개 = 입력 40개
    {"id": "c01", "category": "normal", "text": "원문", "variants": ["변형 글"]}

    python -m eval.a_run_consistency --repeat 2 --limit 3     # 스크립트 확인
    python -m eval.a_run_consistency                          # W9 최종 (× 5회)
    python -m eval.a_run_consistency --systems ours           # 우리 시스템만

호출 수: 우리 (20×5 + 20) = 120회 pipeline, 단순 LLM 120회 (6초 간격 → 약 12분)
중간에 끊겨도 results/cache/a_consistency_calls.jsonl 에서 이어서 함.
결과: results/a_consistency.md
⚠️ 두 방법 모두 Gemini temperature 0. 그래도 흔들릴 수 있어서 모델 이름·실행 날짜를 같이 저장
"""
import argparse
import json
from collections import Counter

from eval.a_eval_common import RESULTS, ROOT, md_table, run_info, save_md

DATA = ROOT / "eval" / "data" / "consistency.jsonl"
CACHE = RESULTS / "cache" / "a_consistency_calls.jsonl"
NAMES = {"ours": "우리 시스템", "llm": "단순 LLM"}


def sig_ours(text: str) -> dict:
    """비교 기준: 전체 판정 / (유형, 판정) 묶음 / 근거 doc_id 묶음"""
    from pipeline import run_pipeline
    res = run_pipeline(text)
    fs = res.get("findings", [])
    return {"verdict": res.get("verdict"),
            "types": sorted(f'{f["subtype"]}:{f["verdict"]}' for f in fs),
            "evidence": sorted({e["doc_id"] for f in fs for e in f.get("evidence", [])})}


def sig_llm(text: str, gap: float) -> dict:
    from eval.a_simple_llm import judge
    out = judge(text, gap_sec=gap)
    return {"verdict": out["verdict"], "types": out["types"], "evidence": []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--systems", default="ours,llm")
    ap.add_argument("--gap", type=float, default=6.0, help="단순 LLM 호출 간격(초)")
    args = ap.parse_args()
    systems = [s.strip() for s in args.systems.split(",") if s.strip()]

    items = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    items = items[: args.limit] if args.limit else items

    # 캐시: (system, id, kind, k) → signature
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    cache = {}
    if CACHE.exists():
        for l in CACHE.read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                cache[(r["system"], r["id"], r["kind"], r["k"])] = r["sig"]
        print(f"[cache] {len(cache)}회 이어서")
    fp = CACHE.open("a", encoding="utf-8")

    def get(system, iid, kind, k, text):
        key = (system, iid, kind, k)
        if key not in cache:
            sig = sig_ours(text) if system == "ours" else sig_llm(text, args.gap)
            cache[key] = sig
            fp.write(json.dumps({"system": system, "id": iid, "kind": kind, "k": k, "sig": sig},
                                ensure_ascii=False) + "\n")
            fp.flush()
        return cache[key]

    rep_rows = {s: [] for s in systems}
    var_rows = {s: [] for s in systems}
    for it in items:
        for s in systems:
            sigs = [get(s, it["id"], "repeat", k, it["text"]) for k in range(args.repeat)]
            v = Counter(x["verdict"] for x in sigs)
            vt = Counter((x["verdict"], tuple(x["types"])) for x in sigs)
            ve = Counter((x["verdict"], tuple(x["types"]), tuple(x["evidence"])) for x in sigs)
            top = v.most_common(1)[0][0]
            rep_rows[s].append({"id": it["id"], "유형": it.get("category", ""),
                                "판정 일치": f"{v.most_common(1)[0][1]}/{args.repeat}",
                                "판정+유형 일치": f"{vt.most_common(1)[0][1]}/{args.repeat}",
                                "근거까지 일치": f"{ve.most_common(1)[0][1]}/{args.repeat}" if s == "ours" else "-",
                                "최빈 판정": top,
                                "나온 판정": ", ".join(f"{k} {n}" for k, n in v.most_common())})
            for j, var in enumerate(it.get("variants", [])):
                vs = get(s, it["id"], f"variant{j + 1}", 0, var)
                var_rows[s].append({"id": f"{it['id']}-v{j + 1}", "유형": it.get("category", ""),
                                    "원문 판정": top, "변형 판정": vs["verdict"],
                                    "같음": "O" if vs["verdict"] == top else "X", "변형 글": var[:40]})
            print(s, rep_rows[s][-1])
    fp.close()

    def rate(rows, key, full):
        return round(sum(r[key] == full for r in rows) / max(len(rows), 1), 4)

    full = f"{args.repeat}/{args.repeat}"
    summary = []
    for s in systems:
        summary.append({"방법": NAMES[s],
                        "반복 판정 일치율": rate(rep_rows[s], "판정 일치", full),
                        "반복 판정+유형 일치율": rate(rep_rows[s], "판정+유형 일치", full),
                        "반복 근거까지 일치율": rate(rep_rows[s], "근거까지 일치", full) if s == "ours" else "-",
                        "변형 판정 일치율": rate(var_rows[s], "같음", "O"),
                        "원문 수": len(rep_rows[s]), "변형 수": len(var_rows[s])})

    sections = [("요약", md_table(summary))]
    for s in systems:
        sections += [(f"반복 — {NAMES[s]}", md_table(rep_rows[s])), (f"변형 — {NAMES[s]}", md_table(var_rows[s]))]
    info = run_info(n_items=len(items), repeat=args.repeat, systems=systems,
                    note="두 방법 모두 config.yaml의 Gemini, temperature 0")
    save_md("a_consistency.md", "4-2. 일관성 실험 (우리 vs 단순 LLM)", sections, info)


if __name__ == "__main__":
    main()
