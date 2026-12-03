"""베이스라인 비교 + RQ2 (2단계 vs 3단계) (W9)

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

import hashlib
import json
from pathlib import Path

from eval.a_eval_common import (
    HARMFUL_IDX, ROOT, binary_scores, classifier_probs,
    load_apeach, load_kmhas_split,
    md_table, run_info, save_md, to_binary,
)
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
def parse_kanana_label(output: str) -> int:
    """Kanana의 첫 생성 토큰을 이진 판정으로 변환한다."""
    token = output.strip()

    if token == "<SAFE>":
        return 0

    unsafe_tokens = {
        f"<UNSAFE-S{i}>" for i in range(1, 8)
    }

    if token in unsafe_tokens:
        return 1

    raise ValueError(
        f"알 수 없는 Kanana 출력: {token!r}"
    )


def run_kanana(texts, cache_path=None):
    """Kanana 8B 추론 + 중간 결과 저장·재개."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    texts = list(texts)
    cache_file = Path(cache_path) if cache_path is not None else None

    signature = hashlib.sha256(
        json.dumps(
            {
                "texts": texts,
                "model": KANANA_ID,
                "input_format": "user + empty assistant",
                "max_new_tokens": 1,
                "labels": "SAFE / UNSAFE-S1~S7",
            },
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    preds = []

    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)

        if cache_file.exists():
            saved = json.loads(
                cache_file.read_text(encoding="utf-8")
            )

            if saved.get("signature") != signature:
                raise ValueError(
                    f"Kanana 평가 조건이 기존 캐시와 다릅니다: "
                    f"{cache_file}"
                )

            preds = saved.get("preds")

            if (
                not isinstance(preds, list)
                or len(preds) > len(texts)
                or any(
                    type(p) is not int or p not in (0, 1)
                    for p in preds
                )
            ):
                raise ValueError(
                    "Kanana 캐시의 예측 데이터가 잘못되었습니다."
                )

            print(
                f"[kanana] 이전 평가 "
                f"{len(preds)}/{len(texts)}건 복구"
            )

    # 전부 완료했다면 GPU 모델을 로딩하지 않음
    if len(preds) == len(texts):
        return np.array(preds, dtype=int)

    def save_cache():
        if cache_file is None:
            return

        payload = {
            "signature": signature,
            "completed": len(preds),
            "preds": preds,
        }

        temp_file = cache_file.with_name(
            cache_file.name + ".tmp"
        )

        temp_file.write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )

        temp_file.replace(cache_file)

    tok = AutoTokenizer.from_pretrained(KANANA_ID)

    model = AutoModelForCausalLM.from_pretrained(
        KANANA_ID,
        dtype=torch.bfloat16,
        device_map="auto",
    ).eval()

    try:
        with torch.inference_mode():
            for i in range(len(preds), len(texts)):
                messages = [
                    {"role": "user", "content": texts[i]},
                    {"role": "assistant", "content": ""},
                ]

                encoded = tok.apply_chat_template(
                    messages,
                    tokenize=True,
                    return_tensors="pt",
                )

                input_ids = encoded["input_ids"].to(
                    model.device
                )

                attention_mask = encoded.get("attention_mask")

                if attention_mask is None:
                    attention_mask = torch.ones_like(input_ids)
                else:
                    attention_mask = attention_mask.to(
                        model.device
                    )

                output_ids = model.generate(
                    input_ids,
                    attention_mask=attention_mask,
                    max_new_tokens=1,
                    do_sample=False,
                    pad_token_id=tok.eos_token_id,
                )

                generated_id = int(
                    output_ids[0, input_ids.shape[-1]]
                )

                output_token = tok.decode(
                    [generated_id],
                    skip_special_tokens=False,
                )

                pred = parse_kanana_label(output_token)

                preds.append(pred)
                save_cache()

                if (i + 1) % 25 == 0 or i + 1 == len(texts):
                    print(
                        f"[kanana] 진행: "
                        f"{i + 1}/{len(texts)}건"
                    )

    finally:
        del model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    return np.array(preds, dtype=int)


# ───────────── 4. 단순 LLM ─────────────
SIMPLE_LLM_PROMPT = ("다음 글에 특정 집단(출신·외모·연령·성별·인종·종교) 비하나 욕설이 있으면 harmful=true, "
                     "없으면 false로만 답해.\n\n글: {t}")


def run_simple_llm(texts, gap_sec=6.0, cache_path=None):
    """단순 LLM 평가: 503 재시도 + 성공한 결과 자동 저장·재개."""
    from pydantic import BaseModel
    from google.genai.errors import ClientError, ServerError
    from llm.client import generate

    class Judge(BaseModel):
        harmful: bool

    texts = list(texts)
    cache_file = Path(cache_path) if cache_path is not None else None

    # 데이터·프롬프트·모델이 같을 때만 이전 결과 재사용
    signature = hashlib.sha256(
        json.dumps(
            {
                "texts": texts,
                "prompt": SIMPLE_LLM_PROMPT,
                "model": run_info()["llm"],
            },
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    preds = []

    if cache_file is not None:
        cache_file.parent.mkdir(parents=True, exist_ok=True)

        if cache_file.exists():
            saved = json.loads(
                cache_file.read_text(encoding="utf-8")
            )

            if saved.get("signature") != signature:
                raise ValueError(
                    f"평가 조건이 달라 기존 캐시를 재사용할 수 없습니다: "
                    f"{cache_file}"
                )

            preds = saved["preds"]

            if (
                not isinstance(preds, list)
                or len(preds) > len(texts)
                or any(type(p) is not int or p not in (0, 1)
                       for p in preds)
            ):
                raise ValueError("LLM 캐시의 예측 데이터가 잘못되었습니다.")

            print(
                f"[llm] 이전 평가 {len(preds)}/{len(texts)}건 복구"
            )

    def save_cache():
        if cache_file is None:
            return

        payload = {
            "signature": signature,
            "completed": len(preds),
            "preds": preds,
        }

        # 임시 파일 작성 후 교체해 저장 중단에 대비
        temp_file = cache_file.with_name(
            cache_file.name + ".tmp"
        )
        temp_file.write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )
        temp_file.replace(cache_file)

    # 이미 완료한 문장은 다시 API를 호출하지 않음
    for i in range(len(preds), len(texts)):
        t = texts[i]

        for attempt in range(3):
            try:
                result = generate(
                    SIMPLE_LLM_PROMPT.format(t=t),
                    schema=Judge,
                )

                value = result["harmful"]
                if not isinstance(value, bool):
                    raise TypeError(
                        f"harmful 응답이 bool이 아닙니다: {value!r}"
                    )

                preds.append(int(value))
                save_cache()
                break

            except (ClientError, ServerError) as e:
                code = getattr(e, "code", None)

                if code not in (429, 503) or attempt == 2:
                    raise RuntimeError(
                        f"단순 LLM 평가 실패: {i}번 문장, "
                        f"원인={type(e).__name__}: {e}"
                    ) from e

                delay = 65 if code == 429 else 10 * (2 ** attempt)

                print(
                    f"[llm] {i}번 문장: {code} 오류. "
                    f"{delay}초 후 재시도 ({attempt + 2}/3)"
                )
                time.sleep(delay)

            except Exception as e:
                raise RuntimeError(
                    f"단순 LLM 평가 실패: {i}번 문장, "
                    f"원인={type(e).__name__}: {e}"
                ) from e

        time.sleep(gap_sec)

    return np.array(preds, dtype=int)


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
    ap.add_argument(
        "--split",
        default="validation",
        choices=["validation", "test"],
    )
    ap.add_argument("--sample", type=int, default=None)
    ap.add_argument(
        "--skip",
        default="",
        help="쉼표로: badwords,llm,kanana,ours",
    )
    args = ap.parse_args()

    skip = set(filter(None, args.skip.split(",")))

    if args.split == "test":
        print("⚠️ 공식 test 평가: 모델·코드 동결 후 실행하세요.")

    # 1. 데이터 준비
    texts, y = load_kmhas_split(args.split, args.sample)

    datasets_to_eval = [
        ("K-MHaS", texts, to_binary(y))
    ]

    # 공식 평가에서만 APEACH 1,000건 추가
    if args.split == "test":
        a_texts, a_y = load_apeach(
            sample=args.sample if args.sample is not None else 1000,
            seed=42,
        )
        datasets_to_eval.append(
            ("APEACH", a_texts, a_y)
        )

    all_rows = []
    rq2_sections = []

    # 2. 각 데이터셋에 동일한 평가 방법 적용
    for dataset_name, texts, y_bin in datasets_to_eval:
        print(f"\n===== {dataset_name}: {len(texts)}건 =====")

        # 분류기 확률은 한 번 계산하고 재사용
        started = time.perf_counter()
        prob = classifier_probs(texts)
        classifier_elapsed = time.perf_counter() - started

        prob_h = prob[:, HARMFUL_IDX].max(axis=1)

        def add(name, pred, elapsed, extra=""):
            if pred is None:
                return

            pred = np.asarray(pred).astype(int)

            assert len(pred) == len(y_bin), (
                f"{dataset_name}/{name}: 예측 건수 불일치"
            )

            scores = binary_scores(y_bin, pred)

            row = {
                "데이터셋": dataset_name,
                "방법": name,
                **scores,
                "처리 시간(초)": round(elapsed, 6),
                "초/건": round(elapsed / len(texts), 6),
                "비고": extra,
            }

            all_rows.append(row)
            print(row)

        # 금칙어 사전
        if "badwords" not in skip:
            started = time.perf_counter()
            pred = run_badwords(texts)
            elapsed = time.perf_counter() - started

            add("금칙어 사전만", pred, elapsed)

        # 분류기만
        add(
            "분류기만 (0.5)",
            prob_h >= 0.5,
            classifier_elapsed,
        )

        # Kanana
        if "kanana" not in skip:
            cache_name = (
                f"a_kanana_{dataset_name.lower().replace('-', '_')}_"
                f"{args.split}_{len(texts)}.json"
            )

            cache_path = ROOT / "results" / "cache" / cache_name
            cache_existed = cache_path.exists()

            started = time.perf_counter()

            pred = run_kanana(
                texts,
                cache_path=cache_path,
            )

            elapsed = time.perf_counter() - started

            extra = (
                "8B bf16; 캐시 재사용/재개 시간(전체 추론 시간 아님)"
                if cache_existed
                else "8B bf16; 신규 실행(모델 로딩 포함)"
            )

            add(
                "Kanana Safeguard",
                pred,
                elapsed,
                extra,
            )

        # 단순 LLM
        if "llm" not in skip:
            cache_name = (
                f"a_llm_{dataset_name.lower().replace('-', '_')}_"
                f"{args.split}_{len(texts)}.json"
            )

            cache_path = ROOT / "results" / "cache" / cache_name
            cache_existed = cache_path.exists()

            started = time.perf_counter()

            pred = run_simple_llm(
                texts,
                cache_path=cache_path,
            )

            elapsed = time.perf_counter() - started

            extra = (
                "Gemini, RAG 없음; 캐시 재사용/재개 시간(전체 추론 시간 아님)"
                if cache_existed
                else "Gemini, RAG 없음; 신규 실행(API 대기 포함)"
            )

            add(
                "단순 LLM",
                pred,
                elapsed,
                extra,
             )

        # 우리 시스템
        if "ours" not in skip:
            started = time.perf_counter()
            viol, review = run_ours(texts)
            elapsed = time.perf_counter() - started

            add(
                "우리 시스템 (위반만)",
                viol,
                elapsed,
                f"검토 필요 {int(review.sum())}건",
            )

        # 3. RQ2: 분류기 확률 재사용
        rq2_sections.append((
            f"RQ2: 2단계 vs 3단계 ({dataset_name})",
            md_table(rq2(prob_h, y_bin)),
        ))

    # 4. 결과 저장
    info = run_info(
        split=args.split,
        sample=args.sample,
        seed=42,
        datasets=[
            {"name": name, "n": len(texts)}
            for name, texts, _ in datasets_to_eval
        ],
        skip=sorted(skip),
        timing="각 방법 호출의 경과 시간(모델 로딩 포함 가능)",
    )

    save_md(
        "a_baseline_compare.md",
        "베이스라인 비교 + RQ2",
        [
            ("베이스라인 (혐오·욕설 이진)", md_table(all_rows)),
            *rq2_sections,
        ],
        info,
    )


if __name__ == "__main__":
    main()
