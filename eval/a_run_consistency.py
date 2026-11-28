"""일관성 실험 (W9 A, 4번)

1) 같은 글을 N번(기본 5) 돌렸을 때 판정이 그대로인가
2) 표현만 바꾼 글(동의어·어순·난독화)에서도 같은 판정인가

입력: eval/data/consistency.jsonl — 한 줄에 하나
    {"id": "c01", "text": "원문", "variants": ["동의어로 바꾼 글", "어순 바꾼 글", "ㅅㅂ→시1발 같은 난독화"]}

    python -m eval.a_run_consistency --repeat 2 --limit 3     # 스크립트 확인 (지금)
    python -m eval.a_run_consistency                          # W9 최종 (× 5회)

결과: results/a_consistency.md
⚠️ Gemini는 temperature 0이어도 조금 흔들릴 수 있음 → 결과에 모델 이름·실행 날짜가 같이 저장됨
"""
import argparse
import json
from collections import Counter

from eval.a_eval_common import ROOT, md_table, run_info, save_md

DATA = ROOT / "eval" / "data" / "consistency.jsonl"


def signature(res: dict) -> tuple:
    """비교 기준: 전체 판정 + (유형, 판정) 묶음 + 근거 doc_id 묶음"""
    fs = res.get("findings", [])
    return (
        res.get("verdict"),
        tuple(sorted((f["subtype"], f["verdict"]) for f in fs)),
        tuple(sorted({e["doc_id"] for f in fs for e in f.get("evidence", [])})),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    from pipeline import run_pipeline
    items = [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    items = items[: args.limit] if args.limit else items

    rep_rows, var_rows = [], []
    for it in items:
        sigs = [signature(run_pipeline(it["text"])) for _ in range(args.repeat)]
        top, n = Counter(sigs).most_common(1)[0]
        rep_rows.append({
            "id": it["id"],
            "판정 일치": f"{Counter(s[0] for s in sigs).most_common(1)[0][1]}/{args.repeat}",
            "판정+유형 일치": f"{Counter(s[:2] for s in sigs).most_common(1)[0][1]}/{args.repeat}",
            "근거까지 일치": f"{n}/{args.repeat}",
            "최빈 판정": top[0],
        })
        for j, v in enumerate(it.get("variants", [])):
            vs = signature(run_pipeline(v))
            var_rows.append({"id": f"{it['id']}-v{j + 1}", "원문 판정": top[0], "변형 판정": vs[0],
                             "같음": "O" if vs[0] == top[0] else "X", "변형 글": v[:40]})
        print(rep_rows[-1])

    def rate(rows, key, full):
        return round(sum(r[key] == full for r in rows) / max(len(rows), 1), 4)

    full = f"{args.repeat}/{args.repeat}"
    summary = [{
        "반복 판정 일치율": rate(rep_rows, "판정 일치", full),
        "반복 판정+유형 일치율": rate(rep_rows, "판정+유형 일치", full),
        "반복 근거까지 일치율": rate(rep_rows, "근거까지 일치", full),
        "변형 판정 일치율": rate(var_rows, "같음", "O"),
    }]
    info = run_info(n_items=len(items), repeat=args.repeat)
    save_md("a_consistency.md", "일관성 실험",
            [("요약", md_table(summary)), ("반복", md_table(rep_rows)), ("변형", md_table(var_rows))], info)


if __name__ == "__main__":
    main()
