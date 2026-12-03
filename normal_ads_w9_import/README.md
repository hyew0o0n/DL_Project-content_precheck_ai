# W9 정상 광고 100개 — 전달 파일 안내

이 ZIP은 업로드된 2026-11-29 v11 자료를 기반으로 실제 데이터·출처를 검토하여 만든 보수적 인수인계본입니다.

- data/b_normal_ads.csv: **입력 원본과 완전히 같은 바이트** (100행, 9열; 추론 호환성 유지)
- data/b_normal_ads_100_evidence.csv: 공식 출처/근거/조건. adn079/082 근거 표현 보완, adn048 본문 출처 유형 보완, adn099/100 개별 공지 URL로 변경
- data/b_normal_ads_100_audit.csv: 각 행의 웹 출처 확인 수준, URL 재사용 횟수, 검토 우선순위, 남은 판단 사항. `independent_gold_label_verified_in_this_audit=0`은 이번 점검에서 독립적 정상 라벨을 확정하지 않았다는 뜻입니다.
- data/b_normal_ads_100_report.md: 검증 요약 및 사용 한계
- W9_Notion_result.md: W9 노션 복사 문안 (주요 결과물은 3개만 언급)
- SHA256SUMS.txt: 생성 파일 SHA256 목록

`reviewed=1`은 원 데이터에서 받은 값입니다. 이번 작업이 인적 골드라벨을 승인했다는 뜻은 아닙니다. 서버 원본을 덮어쓰려면 팀원과 변경 이력을 먼저 확인하고 백업하세요.

A 담당의 추론 환경에 직접 접근하지 못했으므로 FPR 재현 테스트는 수행하지 않았습니다.
