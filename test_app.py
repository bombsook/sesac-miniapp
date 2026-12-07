"""요구사항의 일반 입력을 app.py 함수와 Solar 판정 함수로 확인합니다."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from solar import chat


ROOT = Path(__file__).resolve().parent
REQUIREMENTS_PATH = ROOT / "requirements.md"
LOG_PATH = ROOT / "test_log.md"
SEOUL = ZoneInfo("Asia/Seoul")


def load_app_module():
    # app.py의 화면 코드는 실행하되, 터미널 출력은 테스트 표에 섞이지 않게 합니다.
    import importlib

    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return importlib.import_module("app")


def read_test_cases():
    content = REQUIREMENTS_PATH.read_text(encoding="utf-8")
    section = content.split("## 테스트 입력 4개", maxsplit=1)[1]
    cases = []

    for line in section.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 3 or not re.match(r"^[124]\.", cells[0]):
            continue

        # 빈 입력은 화면에서 확인하므로 실행 대상에서 제외합니다.
        if cells[0].startswith("3."):
            continue

        quoted = re.findall(r"`([^`]+)`", cells[1])
        app_input = quoted[0] if quoted else cells[1]
        cases.append(
            {
                "name": cells[0],
                "input": app_input,
                "criterion": cells[2],
            }
        )

    if len(cases) != 3:
        raise ValueError(
            "requirements.md에서 빈 입력을 뺀 테스트 3개를 찾지 못했습니다. "
            "테스트 표의 1, 2, 4번 행을 확인해 주세요."
        )
    return cases


def call_app_function(app_module, case):
    # 기업 조회와 공시 요약 함수에 화면을 거치지 않고 직접 입력합니다.
    if case["name"].startswith("1."):
        function_name = "feature_1"
        function = getattr(app_module, function_name, None)
        if function is None:
            return None, f"app.py에 {function_name} 함수가 없어 입력을 전달하지 못했습니다."
        try:
            return function(case["input"]), None
        except Exception as error:
            return None, f"{type(error).__name__}: {error}"
    elif case["name"].startswith("2."):
        lookup = getattr(app_module, "feature_1", None)
        summary = getattr(app_module, "feature_2", None)
        if lookup is None or summary is None:
            return None, "app.py에 기업 조회 또는 공시 요약 함수가 없습니다."
        try:
            company_result = lookup(case["input"])
            if company_result.get("status") != "ok" or not company_result.get("announcements"):
                return None, "입력한 기업 자료에 예시 공시가 없습니다."
            return summary(company_result["announcements"][0]), None
        except Exception as error:
            return None, f"{type(error).__name__}: {error}"
    else:
        function_name = "feature_1"

    function = getattr(app_module, function_name, None)
    if function is None:
        return None, f"app.py에 {function_name} 함수가 없어 입력을 전달하지 못했습니다."

    try:
        return function(case["input"]), None
    except Exception as error:  # API 오류도 결과 표에 남깁니다.
        return None, f"{type(error).__name__}: {error}"


def judge_with_solar(case, output, call_error):
    if not os.getenv("UPSTAGE_API_KEY"):
        return "아니요", "UPSTAGE_API_KEY가 없어 Solar 판정을 요청하지 못했습니다."

    output_text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False, default=str)
    if call_error:
        output_text = f"함수 실행 결과 없음. 사유: {call_error}"

    messages = [
        {
            "role": "system",
            "content": (
                "너는 앱 요구사항의 판정자다. 앱 함수의 실제 출력만 보고 확인할 점을 판정한다. "
                "화면 동작은 확인하지 않는다. 함수 출력이 없거나 확인할 근거가 부족하면 반드시 아니요다. "
                "반드시 한 줄로 '예 | 근거: 한 줄 근거' 또는 "
                "'아니요 | 근거: 한 줄 근거' 형식으로만 답한다."
            ),
        },
        {
            "role": "user",
            "content": (
                f"입력: {case['input']}\n"
                f"확인할 점: {case['criterion']}\n"
                f"app.py 함수 출력:\n{output_text}"
            ),
        },
    ]

    try:
        result = chat(messages, model="solar-mini-4-5", temperature=0, max_tokens=200)
        answer = result["choices"][0]["message"]["content"].strip().splitlines()[0]
    except Exception as error:
        return "아니요", f"Solar 판정 요청 실패: {type(error).__name__}: {error}"

    match = re.match(r"^(예|아니요)\s*\|\s*근거:\s*(.+)$", answer)
    if match:
        return match.group(1), match.group(2).strip()
    return "아니요", f"Solar 응답 형식이 예상과 다릅니다: {answer}"


def markdown_cell(value):
    return str(value).replace("|", "／").replace("\r", " ").replace("\n", " ").strip()


def run():
    # 로컬 시연에서는 프로젝트의 기존 환경 변수 설정을 읽어 Solar를 호출합니다.
    load_dotenv(ROOT / ".env", override=True)
    timestamp = datetime.now(SEOUL).strftime("%Y-%m-%d %H:%M:%S KST")
    app_module = load_app_module()
    cases = read_test_cases()
    results = []

    for case in cases:
        output, call_error = call_app_function(app_module, case)
        verdict, reason = judge_with_solar(case, output, call_error)
        results.append((case, verdict, reason))

    lines = [
        f"### 테스트 실행: {timestamp}",
        "",
        "| 테스트 입력 | 판단 | 근거 |",
        "|---|---|---|",
    ]
    for case, verdict, reason in results:
        lines.append(
            f"| {markdown_cell(case['name'])}: {markdown_cell(case['input'])} "
            f"| {verdict} | {markdown_cell(reason)} |"
        )
    table = "\n".join(lines)

    with LOG_PATH.open("a", encoding="utf-8", newline="\n") as log_file:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size:
            log_file.write("\n\n")
        log_file.write(table + "\n")

    print(table)


if __name__ == "__main__":
    run()
