# 4-1. 정상 광고 오탐 (우리 vs 단순 LLM)

```json
{
 "date": "2026-12-03 12:36",
 "llm": "gemini-3.5-flash-lite",
 "classifier": "/home/team17/project/checkpoints/v5/final",
 "n": 100,
 "purpose": "none",
 "data": "data/b_normal_ads.csv"
}
```

## 요약

| 방법 | 오탐(위반) | 오탐률 | 검토 필요 | 검토 필요 비율 | 통과 | 걸린 유형 |
| --- | --- | --- | --- | --- | --- | --- |
| 우리 시스템 | 0/100 | 0.0 | 11/100 | 0.11 | 89/100 | missing_disclosure 11 |
| 단순 LLM | 0/100 | 0.0 | 1/100 | 0.01 | 99/100 | exaggeration 1 |

## 업종별

| 업종 | n | 우리 위반 | 우리 검토 필요 | LLM 위반 | LLM 검토 필요 |
| --- | --- | --- | --- | --- | --- |
| app_service | 10 | 0 | 0 | 0 | 0 |
| beauty | 15 | 0 | 1 | 0 | 1 |
| culture | 10 | 0 | 1 | 0 | 0 |
| education | 10 | 0 | 1 | 0 | 0 |
| electronics | 10 | 0 | 4 | 0 | 0 |
| fashion | 15 | 0 | 2 | 0 | 0 |
| food_beverage | 15 | 0 | 0 | 0 | 0 |
| travel | 15 | 0 | 2 | 0 | 0 |

## 통과가 아닌 문구 (원인 확인용)

| id | 문구 | 우리 | 우리 유형 | LLM | LLM 유형 |
| --- | --- | --- | --- | --- | --- |
| adn001 | [아모레베이직] 블프기념 최대 40% OFF | 검토 필요 | missing_disclosure | 통과 | - |
| adn005 | Galaxy S26 FE 즉시 할인 6% + 삼성카드 3% 결제 혜택 | 검토 필요 | missing_disclosure | 통과 | - |
| adn008 | 오늘의 특가 이벤트 | 검토 필요 | missing_disclosure | 통과 | - |
| adn015 | 무신사 무진장 단독 하루특가 8선 | 검토 필요 | missing_disclosure | 통과 | - |
| adn025 | Galaxy Z Fold8 즉시 할인 5% + New 갤럭시 AI 구독클 | 검토 필요 | missing_disclosure | 통과 | - |
| adn026 | Galaxy Z Flip8 즉시 할인 5% + New 갤럭시 AI 구독클 | 검토 필요 | missing_disclosure | 통과 | - |
| adn031 | [프리메라] 트러블 걱정 없는 퍼펙트 클렌징! | 통과 | - | 검토 필요 | exaggeration |
| adn041 | 단 29시간의 기회, 무진장 오프닝 하루특가 | 검토 필요 | missing_disclosure | 통과 | - |
| adn062 | 인기 해외투어 최대 할인 특가 | 검토 필요 | missing_disclosure | 통과 | - |
| adn066 | 해외 투어 최저가 보상제 | 검토 필요 | missing_disclosure | 통과 | - |
| adn082 | 갤럭시 버즈 온 구매 고객 전용 케이스 30% 할인 쿠폰 | 검토 필요 | missing_disclosure | 통과 | - |
| adn091 | [단독] 매주 금토일 딱 3일간 최대 40% 할인 + 바다동물 풀벡카/아 | 검토 필요 | missing_disclosure | 통과 | - |
