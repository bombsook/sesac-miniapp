"""요구사항의 일반 입력을 app.py 함수와 Solar 판정 함수로 확인합니다."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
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
    section = content.split("## 테스트 입력 8개", maxsplit=1)[1]
    cases = []

    for line in section.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        number_match = re.match(r"^(\d+)", cells[0]) if cells else None
        if len(cells) != 5 or not number_match:
            continue

        # 빈 입력은 화면에서 확인하므로 실행 대상에서 제외합니다.
        number = int(number_match.group(1))
        if number in {3, 7}:
            continue

        cases.append(
            {
                "number": number,
                "name": cells[0],
                "input": cells[3],
                "criterion": cells[4],
            }
        )

    if len(cases) != 6:
        raise ValueError(
            "requirements.md에서 빈 입력을 뺀 테스트 6개를 찾지 못했습니다. "
            "테스트 표의 1, 2, 4, 5, 6, 8번 행을 확인해 주세요."
        )
    return cases


def quoted_input(case):
    """테스트 입력 셀의 인라인 코드에서 실제 입력값을 꺼냅니다."""
    match = re.search(r"`([^`]+)`", case["input"])
    return match.group(1) if match else None


def company_code(case):
    match = re.search(r"DEMO\d{2}", case["input"].upper())
    return match.group(0) if match else None


def call_app_function(app_module, case):
    # 요구사항 표의 입력을 app.py 함수에 화면 없이 직접 전달합니다.
    from sample_data import TARGET_CODE

    number = case["number"]
    lookup = getattr(app_module, "feature_1", None)
    if number == 1:
        code = company_code(case)
        if lookup is None or not code:
            return None, "테스트 입력에서 종목 코드를 찾지 못했거나 조회 함수가 없습니다."
        try:
            return lookup(code), None
        except Exception as error:
            return None, f"{type(error).__name__}: {error}"

    if number == 2:
        chart_builder = getattr(app_module, "build_metric_chart_data", None)
        code = company_code(case)
        if lookup is None or chart_builder is None or not code:
            return None, "테스트 입력의 종목 코드 또는 멀티플 그래프 함수가 없습니다."
        try:
            result = lookup(code)
            return {
                metric: chart_builder(result, metric).to_dict(orient="index")
                for metric in ("PER", "PBR", "PSR")
            }, None
        except Exception as error:
            return None, f"{type(error).__name__}: {error}"

    if number == 4:
        query = quoted_input(case)
        if lookup is None or not query:
            return None, "테스트 입력에서 주제와 다른 입력을 찾지 못했거나 조회 함수가 없습니다."
        try:
            return lookup(query), None
        except Exception as error:
            return None, f"{type(error).__name__}: {error}"

    if number == 5:
        function = getattr(app_module, "feature_3", None)
        code = company_code(case)
        if lookup is None or function is None or not code:
            return None, "테스트 입력의 종목 코드 또는 공시 확인 함수가 없습니다."
        try:
            result = lookup(code)
            announcements = result.get("announcements", [])
            if result.get("status") != "ok" or not announcements:
                return None, "입력한 투자 대상 자료에 예시 공시가 없습니다."
            return function(announcements[0]), None
        except Exception as error:
            return None, f"{type(error).__name__}: {error}"

    if number in {6, 8}:
        function = getattr(app_module, "feature_4", None)
        if lookup is None or function is None:
            return None, "app.py에 투자 대상 조회 또는 공시 요약 함수가 없습니다."
        try:
            result = lookup(TARGET_CODE)
            announcements = result.get("announcements", [])
            if result.get("status") != "ok" or not announcements:
                return None, "투자 대상 자료에 예시 공시가 없습니다."
            disclosure = announcements[0]
            if number == 6:
                body = disclosure["body"]
            else:
                body = quoted_input(case)
                if not body:
                    return None, "테스트 입력에서 주제와 다른 요약 문장을 찾지 못했습니다."
            return function(disclosure, body), None
        except Exception as error:
            return None, f"{type(error).__name__}: {error}"

    return None, f"지원하지 않는 테스트 번호입니다: {number}"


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

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(table)


if __name__ == "__main__":
    run()
