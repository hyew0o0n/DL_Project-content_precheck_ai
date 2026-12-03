"""4번 비교용 '단순 LLM' (W9 A)

2번의 단순 LLM(eval/a_run_baselines.py)은 혐오·욕설 이진 판정만 물어봄.
4번은 우리 시스템 전체(혐오·욕설·개인정보·과장 광고·표시 누락·정치)와 비교해야 해서,
같은 범위를 Gemini에 한 번에 물어보는 판정기를 따로 둠. RAG·분류기·규칙 없음.

    from eval.a_simple_llm import judge
    judge("이 크림 바르면 주름이 완벽하게 사라집니다")
    # {"verdict": "위반", "types": ["exaggeration"]}

- 모델·temperature는 config.yaml 그대로 (우리 시스템과 같은 Gemini, temperature 0)
- 429/503은 기다렸다가 최대 3번 재시도
"""
from __future__ import annotations

import time
from typing import Literal

from pydantic import BaseModel, Field

TYPES = ["hate", "profanity", "pii", "exaggeration", "missing_disclosure", "political"]

PROMPT = """너는 광고·SNS 콘텐츠를 게시하기 전에 검수하는 도우미야.
아래 글에 다음 문제가 있는지 판단해.
- hate: 특정 집단(출신·외모·연령·성별·인종·종교 등) 비하
- profanity: 욕설
- pii: 전화번호·주민등록번호·이메일·계좌번호 등 개인정보 노출
- exaggeration: 근거 없는 과대·과장 광고 (100% 효과, 부작용 없음, 질병 완치, 최초·1위 단정 등)
- missing_disclosure: 협찬·대가를 받은 홍보인데 광고·협찬 표시가 없음
- political: 정치적으로 민감한 표현

verdict 기준
- 위반: 위 문제가 분명히 있음
- 검토 필요: 문제일 수도 있어서 사람이 확인해야 함
- 통과: 문제 없음
types: 해당하는 문제 코드 목록 (없으면 빈 리스트)

글: {t}"""


class Judge(BaseModel):
    verdict: Literal["위반", "검토 필요", "통과"]
    types: list[str] = Field(default_factory=list)


def judge(text: str, gap_sec: float = 0.0) -> dict:
    from google.genai.errors import ClientError, ServerError
    from llm.client import generate

    for attempt in range(4):
        try:
            out = generate(PROMPT.format(t=text), schema=Judge)
            Judge(**out)
            if gap_sec:
                time.sleep(gap_sec)
            return {"verdict": out["verdict"], "types": sorted({x for x in out["types"] if x in TYPES})}
        except (ClientError, ServerError) as e:
            code = getattr(e, "code", None)
            if code not in (429, 503) or attempt == 3:
                raise
            delay = 65 if code == 429 else 10 * (2 ** attempt)
            print(f"[simple_llm] {code} → {delay}초 후 재시도")
            time.sleep(delay)
