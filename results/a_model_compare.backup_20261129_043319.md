# 분류 모델 버전 비교

```json
{
 "date": "2026-11-28 07:07",
 "llm": "gemini-3.5-flash-lite",
 "classifier": "/workspace/project/checkpoints/v5/final",
 "split": "validation",
 "n": 50,
 "sample": 50,
 "threshold": 0.5
}
```

## 요약

| 모델 | macro F1 | micro F1 | K-MHaS 이진 F1 |
| --- | --- | --- | --- |
| v1 KcELECTRA | 0.6706 | 0.8889 | 0.9048 |
| v3 KcELECTRA+cw | 0.6551 | 0.8833 | 0.8837 |
| v5 (채택) | 0.6761 | 0.906 | 0.9048 |

## 라벨별 F1

| 모델 | origin | physical | politics | profanity | age | gender | race | religion | not_hate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| v1 KcELECTRA | 0.909 | 0.909 | 0.889 | 1.0 | 0.8 | 0.6 | 0.0 | 0.0 | 0.929 |
| v3 KcELECTRA+cw | 0.833 | 0.909 | 0.889 | 1.0 | 0.8 | 0.5 | 0.0 | 0.0 | 0.964 |
| v5 (채택) | 0.833 | 0.909 | 0.889 | 1.0 | 0.889 | 0.6 | 0.0 | 0.0 | 0.964 |

## v1 KcELECTRA 라벨별 혼동 (임계값 0.5)

| 라벨 | TP | FP | FN | TN |
| --- | --- | --- | --- | --- |
| origin(출신) | 5 | 1 | 0 | 44 |
| physical(외모) | 5 | 1 | 0 | 44 |
| politics(정치) | 4 | 1 | 0 | 45 |
| profanity(욕설) | 5 | 0 | 0 | 45 |
| age(연령) | 4 | 1 | 1 | 44 |
| gender(성별) | 3 | 2 | 2 | 43 |
| race(인종) | 0 | 0 | 0 | 50 |
| religion(종교) | 0 | 0 | 0 | 50 |
| not_hate(해당없음) | 26 | 2 | 2 | 20 |

## v3 KcELECTRA+cw 라벨별 혼동 (임계값 0.5)

| 라벨 | TP | FP | FN | TN |
| --- | --- | --- | --- | --- |
| origin(출신) | 5 | 2 | 0 | 43 |
| physical(외모) | 5 | 1 | 0 | 44 |
| politics(정치) | 4 | 1 | 0 | 45 |
| profanity(욕설) | 5 | 0 | 0 | 45 |
| age(연령) | 4 | 1 | 1 | 44 |
| gender(성별) | 3 | 4 | 2 | 41 |
| race(인종) | 0 | 0 | 0 | 50 |
| religion(종교) | 0 | 0 | 0 | 50 |
| not_hate(해당없음) | 27 | 1 | 1 | 21 |

## v5 (채택) 라벨별 혼동 (임계값 0.5)

| 라벨 | TP | FP | FN | TN |
| --- | --- | --- | --- | --- |
| origin(출신) | 5 | 2 | 0 | 43 |
| physical(외모) | 5 | 1 | 0 | 44 |
| politics(정치) | 4 | 1 | 0 | 45 |
| profanity(욕설) | 5 | 0 | 0 | 45 |
| age(연령) | 4 | 0 | 1 | 45 |
| gender(성별) | 3 | 2 | 2 | 43 |
| race(인종) | 0 | 0 | 0 | 50 |
| religion(종교) | 0 | 0 | 0 | 50 |
| not_hate(해당없음) | 27 | 1 | 1 | 21 |
