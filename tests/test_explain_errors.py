"""엔진 오류 코드(too_big:<id>)를 사용자가 알아듣는 문장으로 바꾼다."""

from demo.server import explain_errors

DATA = {
    "parts": [
        {"id": "구성요소158", "outer": [[0, 0], [1672.5, 0], [1672.5, 532.8], [0, 532.8]], "rotations": [0, 180]},
        {"id": "큰판", "outer": [[0, 0], [3000, 0], [3000, 3000], [0, 3000]], "rotations": [0, 180]},
    ],
    "sheets": [{"id": "원판1", "width": 1220, "height": 2440, "margin": 10}],
}


def test_too_big_names_part_sizes_and_suggests_rotation():
    msg = explain_errors(["too_big:구성요소158"], DATA)[0]
    assert "구성요소158" in msg and "1673×533" in msg and "1200×2420" in msg
    assert "90" in msg  # 90도 돌리면 들어간다


def test_too_big_without_rotation_hint_suggests_bigger_sheet():
    msg = explain_errors(["too_big:큰판"], DATA)[0]
    assert "큰판" in msg and "원판" in msg and "90도로 돌리면" not in msg


def test_other_errors_pass_through():
    assert explain_errors(["엔진 프로세스가 결과 없이 종료되었습니다"], DATA) == ["엔진 프로세스가 결과 없이 종료되었습니다"]
    assert explain_errors(["too_big:없는파트"], None)[0].startswith("'없는파트'")
