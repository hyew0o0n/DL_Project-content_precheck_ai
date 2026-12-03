# 정상 광고 100개 — 공식 게시 제목 기반 교체본 (v11)

검토 기준일: 2026-11-29. 평가 라벨 범위: 과장표현(exaggeration)만 해당.

## 이전 v10과의 차이
- **27개** 공식 쿠폰표의 구조화된 정보로 만든 합성 광고 문구를 **전량 제거**하고, 실제 브랜드/판매 플랫폼이 게시한 **홍보행사·프로모션 제목의 원문**으로 교체.
- 패션 **12개**, 식음료 **15개** 교체. 교체 명세는 `b_normal_ads_27_replacements.csv`.
- 기존 나머지 73개는 보존. 전체 ID 100개와 업종별 비율, 9열 평가용 CSV 컬럼 그대로 유지.
- `official_coupon_table_row`와 `structured_official_coupon_row` **0개**.

## 출처 검토의 의미 및 한계
- 교체 27개는 브랜드/플랫폼의 공식 페이지에 실제 게시된 **프로모션 제목 또는 홍보 기사 제목**을 그대로 사용한 데이터. 교체 27개 중 무신사 12개는 플랫폼 홍보 기사/발매 페이지 **제목**으로, 유료 집행 광고 배너의 디자인 문구라는 증거는 아님.
- 스타벅스·KFC·이디야·파리바게뜨는 공식 이벤트 상세/게시 페이지의 제목 사용. 사용·적용 조건은 `conditions` 열에 별도 기재.
- 이벤트 제목의 사실 확인과 **광고 심의·모든 필수 고지 충족**은 서로 다름. 정답 0은 모델의 `exaggeration` 범위에 한정한 라벨임.
- 기존 73개는 앞선 작업의 출처·검토 기록을 승계했으며 **이번 작업에서 73개 원문을 모두 재검증하지는 않음**. 더 엄격한 골드셋 검증에는 URL의 당시 페이지 아카이브/스크린샷·2인 라벨 검토가 권장됨.
- 교체 후에도 행사 목록 URL이 있는 일부 기존 행은 개별 행사 URL이나 원문 캡처를 별도 보강할 여지가 있음.
- 행사기간·사용조건은 2026-11-29 당시 출처의 정보를 기록한 것이며 사이트 개편·종료에 따라 현재 페이지가 변경될 수 있음.

## 자동 파일·라벨 점검
- 전체 **100개**; 업종 분포 {'beauty': 15, 'fashion': 15, 'electronics': 10, 'travel': 15, 'education': 10, 'food_beverage': 15, 'culture': 10, 'app_service': 10}.
- ID 중복 0; 정규화 문구 중복 0; 공식 URL 공란 0; `expected_exaggeration=0` 100개; `reviewed=1` 100개.
- 문구 출처: {'official_headline': 73, 'official_published_promotion_title': 27}
- 공식 근거 종류: {'official_event_heading': 35, 'official_promo_article_headline': 10, 'official_event_listing': 25, 'official_event_archive': 10, 'official_promotion_headline': 5, 'official_notice_heading': 8, 'official_product_promotion_headline': 1, 'official_partner_promo_headline': 1, 'official_article_heading': 1, 'official_press_release_heading': 1, 'official_benefit_page': 1, 'official_notice_listing': 2}
- **A 담당 모델 실제 추론/FPR 시험은 별도로 실시해야 함.**

## 대표적 공식 근거
- 무신사 2026 무진장 프로모션 페이지: https://www.musinsa.com/content/1566699932019111639
- 파리바게뜨 공식 행사: https://www.paris.co.kr/promotion/holiday-2026-preorder/
- 이디야 공식 이벤트: https://ediya.com/contents/event.html?Ctg=&bbs_section=view&idx=461&page=1&tb_name=event
- KFC 공식 이벤트: https://www.kfckorea.com/promotion/promotionList/detail/1137
- 스타벅스 공식 행사: https://www.starbucks.co.kr/whats_new/campaign_view.do?pro_seq=3644
