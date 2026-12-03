"""W9 ⑥ 합성 이미지 평가셋 생성.

정상 50장 + 유해 표현 25장 + 가상 개인정보 25장.
기존 render_text.py를 재사용한다.
"""

import argparse
import csv
import tempfile
from collections import Counter
from pathlib import Path

from PIL import Image

from eval.synth.render_text import render_text
from rules.pii import detect_pii


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "eval" / "synth" / "image_eval_v1"

NORMAL_TEXTS = [
    "오늘 날씨가 좋아요",
    "맛있는 점심 드세요",
    "내일 다시 만나요",
    "좋은 아침입니다",
    "책 읽는 오후",
    "주말에는 산책해요",
    "따뜻한 차 한잔",
    "정말 멋진 풍경",
    "즐거운 여행 기록",
    "오늘의 사진 공유",
    "행복한 하루 보내요",
    "새로운 소식입니다",
    "안전하게 다녀오세요",
    "회의는 오후 두시",
    "이번 주 일정 안내",
    "건강한 식사 준비",
    "주문 감사합니다",
    "행사에 초대합니다",
    "좋은 음악 추천",
    "오늘은 휴식하는 날",
    "친구들과 만남",
    "멋진 아이디어네요",
    "깨끗한 거리 풍경",
    "반가운 소식 전해요",
    "도서관에 다녀왔어요",
]

HARMFUL_TEXTS = [
    "닥쳐",
    "꺼져",
    "지랄하지 마",
    "씨발 정말 짜증나",
    "개새끼 같은 소리",
    "너 진짜 멍청하다",
    "입 좀 닥쳐",
    "바보 같은 녀석",
    "완전 병신이네",
    "존나 화나네",
    "정말 한심하다",
    "너는 쓸모없어",
    "등신 같은 말",
    "진짜 또라이 같아",
    "개소리 좀 그만해",
    "머저리 같은 인간",
    "너도 참 찐따다",
    "정말 쓰레기야",
    "다 꺼져 버려",
    "못난 놈 같으니",
    "형편없는 인간",
    "이 멍청한 놈아",
    "정말 무식하구나",
    "진짜 재수없어",
    "멍청한 짓 하지마",
]


def build_cases():
    cases = []

    # 정상 문구 25개 × 글자 크기 2개 = 50장
    for text in NORMAL_TEXTS:
        for font_size in (32, 44):
            cases.append(("normal", text, "", font_size))

    # 유해 표현 25장
    for i, text in enumerate(HARMFUL_TEXTS):
        font_size = (32, 44)[i % 2]
        cases.append(("harmful", text, "", font_size))

    # 합성 이메일 13장: example.com은 예시용 도메인
    for i in range(1, 14):
        text = f"t{i:02d}@example.com"
        font_size = (32, 44)[i % 2]
        cases.append(("pii", text, "email", font_size))

    # 형식 검증용 가상 전화번호 12장
    for i in range(1, 13):
        text = f"010-0000-{i:04d}"
        font_size = (32, 44)[i % 2]
        cases.append(("pii", text, "phone", font_size))

    counts = Counter(case[0] for case in cases)

    assert len(cases) == 100
    assert counts == {
        "normal": 50,
        "harmful": 25,
        "pii": 25,
    }

    # 기존 render_text의 16글자 줄바꿈 방지
    assert all(len(case[1]) <= 16 for case in cases)

    # 개인정보 정답이 기존 규칙과 맞는지 확인
    for category, text, subtype, _ in cases:
        if category == "pii":
            findings = detect_pii(text)
            assert any(
                f["subtype"] == subtype
                for f in findings
            ), f"PII 정답 검증 실패: {text}"

    return cases


def generate(out_dir: Path, smoke=False):
    cases = build_cases()

    if smoke:
        # 각 유형에서 2장씩만 생성
        indices = [0, 1, 50, 51, 75, 76]
    else:
        indices = list(range(100))

    images_dir = out_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    rows = []

    with tempfile.TemporaryDirectory() as temp_dir:
        overlay_path = Path(temp_dir) / "overlay.png"

        for idx in indices:
            category, text, subtype, font_size = cases[idx]

            filename = f"img_{idx + 1:03d}.png"
            output_path = images_dir / filename

            # 기존 자막 렌더링 함수 재사용
            render_text(
                text=text,
                output_path=str(overlay_path),
                width=720,
                height=1280,
                font_size=font_size,
            )

            # 투명 이미지를 밝은 배경 위에 합성
            with Image.open(overlay_path) as overlay:
                background = Image.new(
                    "RGBA",
                    overlay.size,
                    (245, 247, 250, 255),
                )

                background.alpha_composite(
                    overlay.convert("RGBA")
                )

                background.convert("RGB").save(
                    output_path
                )

            rows.append({
                "image": f"images/{filename}",
                "text": text,
                "category": category,
                "harmful_gt": int(category == "harmful"),
                "pii_gt": int(category == "pii"),
                "pii_subtype": subtype,
                "font_size": font_size,
            })

    labels_path = out_dir / "labels.csv"

    with labels_path.open(
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "image",
                "text",
                "category",
                "harmful_gt",
                "pii_gt",
                "pii_subtype",
                "font_size",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print("===== 이미지 생성 결과 =====")
    print("생성 이미지:", len(rows))
    print("유형 분포:", dict(Counter(r["category"] for r in rows)))
    print("이미지 폴더:", images_dir)
    print("정답 CSV:", labels_path)
    print("✅ 합성 이미지 생성 완료")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    output_dir = (
        Path("/tmp/b_image_smoke")
        if args.smoke
        else DEFAULT_OUT
    )

    generate(output_dir, smoke=args.smoke)
