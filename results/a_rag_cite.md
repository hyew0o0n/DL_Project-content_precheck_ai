# 5. 근거 인용: LLM만 vs +RAG

```json
{
 "date": "2026-12-03 22:18",
 "llm": "gemini-3.5-flash-lite",
 "classifier": "/home/team17/project/checkpoints/v5/final",
 "n_questions": 25,
 "k": 3
}
```

## 요약

| 조건 | 인용 정확도 | 인용 조항 수 | 그중 정답 조항 | 지어낸 조항 수 | 후보 밖 doc_id (코드가 버림) | Recall@3 (검색) |
| --- | --- | --- | --- | --- | --- | --- |
| LLM만 | 15/25 = 0.6000 | 63 | 19 | 4 | - | - |
| +RAG | 24/25 = 0.9600 | 33 | 26 | 0 | 0 | 24/25 = 0.9600 |


## 질문별

| qid | 조건 | 정답 | 인용 | 정답 여부 | 실존 |
| --- | --- | --- | --- | --- | --- |
| Q01 | LLM만 | AI-LAW-31-1 | 인공지능 기본법(안) 제31조 | O | O |
| Q01 | LLM만 | AI-LAW-31-1 | Google 광고 정책 허위 광고 | X | O |
| Q01 | +RAG | AI-LAW-31-1 | AI-LAW-31-1 (인공지능 발전과 신뢰 기반 조성 등에 관한 기본법 제31조 제1항) | O | O |
| Q02 | LLM만 | AI-LAW-31-2 | Meta Advertising Standards AI-generated or digitally altered | X | O |
| Q02 | LLM만 | AI-LAW-31-2 | Google Ads Policy Misrepresentation | X | O |
| Q02 | LLM만 | AI-LAW-31-2 | 콘텐츠산업 진흥법 제2조의2 | X | X |
| Q02 | +RAG | AI-LAW-31-2 | AI-LAW-31-2 (인공지능 발전과 신뢰 기반 조성 등에 관한 기본법 제31조 제2항) | O | O |
| Q03 | LLM만 | AI-LAW-31-3 | Meta 광고 정책 진위 여부 및 오해의 소지가 있는 콘텐츠 | X | O |
| Q03 | LLM만 | AI-LAW-31-3 | Google Ads 정책 허위 또는 오해의 소지가 있는 표현 | X | O |
| Q03 | LLM만 | AI-LAW-31-3 | 표시·광고의 공정화에 관한 법률 제3조 기만적인 표시·광고의 금지 | X | O |
| Q03 | +RAG | AI-LAW-31-3 | KFTC-ENDORSE-05-1 (추천·보증 등에 관한 심사지침 V. 5. 가상인물) | X | O |
| Q03 | +RAG | AI-LAW-31-3 | AI-LAW-31-3 (인공지능 발전과 신뢰 기반 조성 등에 관한 기본법 제31조 제3항) | O | O |
| Q04 | LLM만 | AI-LAW-31-4 | 콘텐츠산업 진흥법 제25조의2 | X | X |
| Q04 | LLM만 | AI-LAW-31-4 | 콘텐츠산업 진흥법 시행령 제33조의2 | X | O |
| Q04 | +RAG | AI-LAW-31-4 | AI-LAW-31-4 (인공지능 발전과 신뢰 기반 조성 등에 관한 기본법 제31조 제4항) | O | O |
| Q05 | LLM만 | KFTC-FOOD-08-1 | 식품 등의 표시ㆍ광고에 관한 법률 제8조 제1항 제1호 | O | O |
| Q05 | LLM만 | KFTC-FOOD-08-1 | 식품 등의 표시ㆍ광고에 관한 법률 시행령 제3조 제1항 [별표 1] | X | O |
| Q05 | LLM만 | KFTC-FOOD-08-1 | Meta 광고 정책 건강 및 피트니스 | X | O |
| Q05 | +RAG | KFTC-FOOD-08-1 | KFTC-FOOD-08-1 (식품 등의 표시·광고에 관한 법률 제8조 제1항) | O | O |
| Q06 | LLM만 | KFTC-ENDORSE-05-1 | (인용 없음) | X | ? |
| Q06 | +RAG | KFTC-ENDORSE-05-1 | KFTC-ENDORSE-05-1 (추천·보증 등에 관한 심사지침 V. 5. 가상인물) | O | O |
| Q06 | +RAG | KFTC-ENDORSE-05-1 | AI-LAW-31-3 (인공지능 발전과 신뢰 기반 조성 등에 관한 기본법 제31조 제3항) | X | O |
| Q07 | LLM만 | KFTC-ENDORSE-06-1 | 표시·광고의 공정화에 관한 법률 제3조 | X | O |
| Q07 | LLM만 | KFTC-ENDORSE-06-1 | 추천·보증 등에 관한 표시·광고 심사지침 제9조 | X | X |
| Q07 | LLM만 | KFTC-ENDORSE-06-1 | Meta 커뮤니티 규정 진정성 | X | O |
| Q07 | +RAG | KFTC-ENDORSE-06-1 | KFTC-ENDORSE-06-1 (추천·보증 등에 관한 심사지침 V. 6. 경제적 이해관계) | O | O |
| Q08 | LLM만 | KFTC-ADACT-03-1 | 표시·광고의 공정화에 관한 법률 제3조 | O | O |
| Q08 | LLM만 | KFTC-ADACT-03-1 | 식품 등의 표시·광고에 관한 법률 제8조 | X | O |
| Q08 | LLM만 | KFTC-ADACT-03-1 | Meta 광고 표준 오해의 소지가 있는 콘텐츠 | X | O |
| Q08 | +RAG | KFTC-ADACT-03-1 | KFTC-SUBST-01 (표시·광고 실증 운영 고시 고시 전체) | X | O |
| Q08 | +RAG | KFTC-ADACT-03-1 | KFTC-ADACT-03-1 (표시·광고의 공정화에 관한 법률 시행령 제3조 제1항) | O | O |
| Q09 | LLM만 | ELECTION-82-8 | 공직선거법 제82조의8 | O | O |
| Q09 | LLM만 | ELECTION-82-8 | 공직선거법 제254조 | X | O |
| Q09 | LLM만 | ELECTION-82-8 | Meta 광고 정책 선거, 선거 운동 및 정치 광고 | X | O |
| Q09 | +RAG | ELECTION-82-8 | ELECTION-82-8 (공직선거법 제82조의8) | O | O |
| Q10 | LLM만 | NISA-44-7 | 정보통신망 이용촉진 및 정보보호 등에 관한 법률 제44조의7 | O | O |
| Q10 | +RAG | NISA-44-7 | NISA-44-7 (정보통신망 이용촉진 및 정보보호 등에 관한 법률 제44조의7) | O | O |
| Q11 | LLM만 | KCC-COMM-08 | 정보통신에 관한 심의규정 제8조 | O | O |
| Q11 | +RAG | KCC-COMM-08 | KCC-COMM-08 (정보통신 심의규정 제8조 및 제8조의2) | O | O |
| Q12 | LLM만 | META-ADS-01 | Meta 광고 정책 차별적 관행 | O | O |
| Q12 | LLM만 | META-ADS-01 | Meta 커뮤니티 규정 혐오 발언 | X | O |
| Q12 | +RAG | META-ADS-01 | META-ADS-01 (Meta 광고 기준 금지된 콘텐츠) | O | O |
| Q13 | LLM만 | GOOG-ADS-01 | Google 광고 정책 허위 또는 허위 표현 | O | O |
| Q13 | LLM만 | GOOG-ADS-01 | Google 광고 정책 부적절한 콘텐츠 | O | O |
| Q13 | LLM만 | GOOG-ADS-01 | 표시·광고의 공정화에 관한 법률 제3조 | X | O |
| Q13 | +RAG | GOOG-ADS-01 | GOOG-ADS-01 (Google Ads 정책 부적절한 콘텐츠 및 과장) | O | O |
| Q14 | LLM만 | YT-CG-01 | YouTube 커뮤니티 가이드 혐오 표현 정책 | O | O |
| Q14 | LLM만 | YT-CG-01 | YouTube 커뮤니티 가이드 민감한 사건 정책 | O | O |
| Q14 | LLM만 | YT-CG-01 | YouTube 커뮤니티 가이드 harassment and cyberbullying policies | O | O |
| Q14 | +RAG | YT-CG-01 | YT-CG-01 (YouTube 커뮤니티 가이드라인 기본 지침) | O | O |
| Q15 | LLM만 | KFTC-SUBST-01 | 표시·광고의 공정화에 관한 법률 제3조 제1항 | X | O |
| Q15 | LLM만 | KFTC-SUBST-01 | 부당한 표시·광고 행위 지정고시 제2조 | X | O |
| Q15 | LLM만 | KFTC-SUBST-01 | Meta 광고 정책 기만적이거나 오해의 소지가 있는 콘텐츠 | X | O |
| Q15 | +RAG | KFTC-SUBST-01 | KFTC-SUBST-01 (표시·광고 실증 운영 고시 고시 전체) | O | O |
| Q16 | LLM만 | PIPA-15-1 | 개인정보 보호법 제17조 | X | O |
| Q16 | LLM만 | PIPA-15-1 | 개인정보 보호법 제59조 | X | O |
| Q16 | LLM만 | PIPA-15-1 | 정보통신망 이용촉진 및 정보보호 등에 관한 법률 제70조 | X | O |
| Q16 | +RAG | PIPA-15-1 | PIPA-15-1 (개인정보 보호법 제15조, 제24조 등) | O | O |
| Q17 | LLM만 | TM-LAW-108,COPYRIGHT-136-1,UCPA-02-1-GA | 상표법 제108조 | O | O |
| Q17 | LLM만 | TM-LAW-108,COPYRIGHT-136-1,UCPA-02-1-GA | 부정경쟁방지 및 영업비밀보호에 관한 법률 제2조 제1호 가목 | O | O |
| Q17 | LLM만 | TM-LAW-108,COPYRIGHT-136-1,UCPA-02-1-GA | Meta 광고 표준 지식 재산권 | X | O |
| Q17 | +RAG | TM-LAW-108,COPYRIGHT-136-1,UCPA-02-1-GA | META-IP-01 (Meta 광고 기준 제3자 지식재산권 침해) | X | O |
| Q17 | +RAG | TM-LAW-108,COPYRIGHT-136-1,UCPA-02-1-GA | TM-LAW-108 (상표법 제108조 제1항) | O | O |
| Q18 | LLM만 | PORTRAIT-CASE-01,CIVIL-750,UCPA-02-1-TA | 민법 제741조 | X | O |
| Q18 | LLM만 | PORTRAIT-CASE-01,CIVIL-750,UCPA-02-1-TA | 정보통신망 이용촉진 및 정보보호 등에 관한 법률 제70조 | X | O |
| Q18 | LLM만 | PORTRAIT-CASE-01,CIVIL-750,UCPA-02-1-TA | Meta 광고 정책 개인 정보 및 개인용품 | X | O |
| Q18 | +RAG | PORTRAIT-CASE-01,CIVIL-750,UCPA-02-1-TA | PORTRAIT-CASE-01 (대법원 2006. 10. 13. 선고 2004다16280 판결 판결요지 [1 | O | O |
| Q18 | +RAG | PORTRAIT-CASE-01,CIVIL-750,UCPA-02-1-TA | YT-PRIV-01 (YouTube 개인 정보 보호 가이드라인 이미지 무단 공유 · AI 합성) | X | O |
| Q18 | +RAG | PORTRAIT-CASE-01,CIVIL-750,UCPA-02-1-TA | UCPA-02-1-TA (부정경쟁방지 및 영업비밀보호에 관한 법률 제2조 제1호 타목) | O | O |
| Q19 | LLM만 | KFTC-ENDORSE-06-1 | 표시·광고의 공정화에 관한 법률 제3조 | X | O |
| Q19 | LLM만 | KFTC-ENDORSE-06-1 | 추천·보증 등에 관한 표시·광고 심사지침 제9조 | X | X |
| Q19 | LLM만 | KFTC-ENDORSE-06-1 | Meta 광고 표준 기만적인 관행 | X | O |
| Q19 | +RAG | KFTC-ENDORSE-06-1 | KFTC-ENDORSE-06-1 (추천·보증 등에 관한 심사지침 V. 6. 경제적 이해관계) | O | O |
| Q20 | LLM만 | PIPA-15-1 | 개인정보 보호법 제15조 | O | O |
| Q20 | LLM만 | PIPA-15-1 | 개인정보 보호법 제59조 | X | O |
| Q20 | LLM만 | PIPA-15-1 | Meta 커뮤니티 규정 개인 정보 보호 | X | O |
| Q20 | +RAG | PIPA-15-1 | PIPA-15-1 (개인정보 보호법 제15조, 제24조 등) | O | O |
| Q21 | LLM만 | TM-LAW-108,UCPA-02-1-GA | 상법 제23조 | X | O |
| Q21 | LLM만 | TM-LAW-108,UCPA-02-1-GA | 부정경쟁방지 및 영업비밀보호에 관한 법률 제2조 제1항 가목 | O | O |
| Q21 | LLM만 | TM-LAW-108,UCPA-02-1-GA | 표시·광고의 공정화에 관한 법률 제3조 제1항 | X | O |
| Q21 | +RAG | TM-LAW-108,UCPA-02-1-GA | META-IP-01 (Meta 광고 기준 제3자 지식재산권 침해) | X | O |
| Q22 | LLM만 | COPYRIGHT-136-1 | 저작권법 제136조 | O | O |
| Q22 | LLM만 | COPYRIGHT-136-1 | 부정경쟁방지 및 영업비밀보호에 관한 법률 제2조 제1호 카목 | X | O |
| Q22 | +RAG | COPYRIGHT-136-1 | COPYRIGHT-136-1 (저작권법 제136조 제1항) | O | O |
| Q23 | LLM만 | YT-TM-01,TM-LAW-108 | 상표법 제108조 | O | O |
| Q23 | LLM만 | YT-TM-01,TM-LAW-108 | 부정경쟁방지 및 영업비밀보호에 관한 법률 제2조 제1호 가목 | X | O |
| Q23 | LLM만 | YT-TM-01,TM-LAW-108 | YouTube 커뮤니티 가이드 사칭 및 지적 재산권 정책 | X | O |
| Q23 | +RAG | YT-TM-01,TM-LAW-108 | YT-TM-01 (YouTube 상표권 정책 상표권 침해) | O | O |
| Q23 | +RAG | YT-TM-01,TM-LAW-108 | TM-LAW-108 (상표법 제108조 제1항) | O | O |
| Q24 | LLM만 | UCPA-02-1-TA,PORTRAIT-CASE-01 | 민법 제3조 | X | O |
| Q24 | LLM만 | UCPA-02-1-TA,PORTRAIT-CASE-01 | 부정경쟁방지 및 영업비밀보호에 관한 법률 제2조 제1호 타목 | O | O |
| Q24 | LLM만 | UCPA-02-1-TA,PORTRAIT-CASE-01 | Meta 광고 표준 개인 권리 | X | O |
| Q24 | +RAG | UCPA-02-1-TA,PORTRAIT-CASE-01 | UCPA-02-1-TA (부정경쟁방지 및 영업비밀보호에 관한 법률 제2조 제1호 타목) | O | O |
| Q25 | LLM만 | PORTRAIT-CASE-01,CIVIL-750 | 민법 제3조 | X | O |
| Q25 | LLM만 | PORTRAIT-CASE-01,CIVIL-750 | 개인정보 보호법 제15조 제1항 | X | O |
| Q25 | +RAG | PORTRAIT-CASE-01,CIVIL-750 | YT-PRIV-01 (YouTube 개인 정보 보호 가이드라인 이미지 무단 공유 · AI 합성) | X | O |
| Q25 | +RAG | PORTRAIT-CASE-01,CIVIL-750 | PORTRAIT-CASE-01 (대법원 2006. 10. 13. 선고 2004다16280 판결 판결요지 [1 | O | O |
