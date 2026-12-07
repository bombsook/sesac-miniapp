# 미니 앱: 가상 피어 비교와 공시 요약을 한 화면에서 보여 줍니다.
# 실행: uv run streamlit run app.py
import os
import re

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

from sample_data import COMPANIES, PEER_CODES, TARGET_CODE, YEARS
from solar import chat

# 바꿀 자리: SYSTEM_PROMPT 와 생성 파라미터
SYSTEM_PROMPT = (
    "너는 공시 요약 도우미다. 입력된 공시 본문만 근거로 한국어 다섯 줄을 작성한다. "
    "줄바꿈으로 구분된 정확히 5줄이어야 한다. 입력에 없는 사실, 이름, 숫자, 전망은 만들지 않는다. "
    "본문은 가상 시연 자료일 수 있으므로 실제 사실인 것처럼 확대 해석하지 않는다. "
    "가능하면 공시 주제, 주요 수치, 추진 일정, 재원, 유의사항 순으로 한 줄씩 정리한다."
)
MODEL = "solar-mini-4-5"
TEMPERATURE = 0.0
MAX_TOKENS = 500

KEY_HELP = ".env 파일에 UPSTAGE_API_KEY=키 한 줄을 적고 저장합니다. 배포한 앱은 Streamlit Secrets에 같은 이름으로 넣습니다."


# 바꿀 자리: 핵심 기능 함수와 화면. 종목 조회, 멀티플 그래프, 공시 요약을 다룹니다.
def feature_1(code):
    """준비된 종목 코드를 확인해 대상, 비교기업, 지표, 공시를 돌려줍니다."""
    normalized = str(code or "").strip().upper()
    if not normalized:
        return {"status": "empty", "message": "종목 코드를 입력해 주세요."}
    if normalized != TARGET_CODE:
        if re.fullmatch(r"DEMO\d{2}", normalized) and normalized not in COMPANIES:
            return {"status": "not_found", "message": f"{normalized} 자료를 찾을 수 없습니다."}
        if normalized in PEER_CODES:
            return {"status": "unsupported", "message": "시연 버전의 투자 대상은 DEMO01로 고정되어 있습니다."}
        return {"status": "unsupported", "message": "지원하지 않는 입력입니다. 예시 종목 코드 DEMO01을 입력해 주세요."}

    target = COMPANIES[TARGET_CODE]
    peers = [COMPANIES[peer_code] for peer_code in PEER_CODES]
    return {
        "status": "ok",
        "target": target,
        "peers": peers,
        "companies": [target, *peers],
        "announcements": target["announcements"],
        "years": YEARS,
        "demo_label": "모든 기업·수치·공시는 시연을 위해 만든 가상 자료입니다.",
    }


def build_metric_chart_data(result, metric):
    """한 지표에 대해 기업 열 10개와 비교기업 평균 열을 만듭니다."""
    if metric not in {"PER", "PBR", "PSR"}:
        raise ValueError("지원하지 않는 멀티플입니다.")
    records = []
    for year_index, year in enumerate(result["years"]):
        row = {"연도": year}
        for company in result["companies"]:
            label = f"{company['code']} {company['name']}"
            row[label] = company["metrics"][metric][year_index]
        peer_values = [company["metrics"][metric][year_index] for company in result["peers"]]
        row["비교기업 평균"] = sum(peer_values) / len(peer_values)
        records.append(row)
    return pd.DataFrame(records).set_index("연도")


def feature_2(disclosure):
    """가상 공시를 Solar로 요약하고, 미리 준비된 예시 링크를 함께 돌려줍니다."""
    if not isinstance(disclosure, dict) or not disclosure.get("body"):
        raise ValueError("요약할 공시 본문이 없습니다.")
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"공시 제목: {disclosure['title']}\n공시 본문:\n{disclosure['body']}\n\n정확히 다섯 줄로 요약해 주세요.",
        },
    ]
    response = chat(messages, model=MODEL, temperature=TEMPERATURE, max_tokens=MAX_TOKENS)
    summary = response["choices"][0]["message"]["content"].strip()
    lines = [line.strip() for line in summary.splitlines() if line.strip()]
    if len(lines) != 5:
        raise ValueError("Solar 응답이 다섯 줄 형식이 아닙니다.")
    return {"summary": "\n".join(lines), "url": disclosure["url"]}


def feature_3(disclosure):
    """투자 대상 기업에서 준비한 가상 공시만 확인할 수 있게 돌려줍니다."""
    if not isinstance(disclosure, dict):
        return {"status": "empty", "message": "공시를 선택해 주세요."}

    for example in COMPANIES[TARGET_CODE]["announcements"]:
        if disclosure.get("url") == example["url"]:
            return {
                "status": "ok",
                "disclosure": example,
                "demo_label": "시연용 가상 공시입니다. 링크는 예시 주소입니다.",
            }

    return {"status": "unsupported", "message": "목록에 있는 시연용 공시만 확인할 수 있습니다."}


def feature_4(disclosure, body):
    """선택한 가상 공시의 원문만 Solar에 보내 다섯 줄로 요약합니다."""
    selected = feature_3(disclosure)
    if selected["status"] != "ok":
        return selected

    if not isinstance(body, str) or not body.strip():
        return {"status": "empty", "message": "공시를 선택해 주세요."}

    original = selected["disclosure"]
    if body.strip() != original["body"].strip():
        return {
            "status": "unsupported",
            "message": "시연 버전에서는 선택한 가상 공시 본문만 요약할 수 있습니다.",
        }

    return {"status": "ok", **feature_2(original)}


def error_text(error):
    if isinstance(error, requests.HTTPError):
        code = error.response.status_code
        if code == 401:
            return "키가 맞지 않습니다(401). .env의 UPSTAGE_API_KEY를 확인합니다. 배포한 앱은 Streamlit Secrets를 확인합니다."
        if code == 403:
            return "이 키로는 호출할 수 없습니다(403). Upstage Console에서 크레딧을 확인합니다."
        if code == 429:
            return "요청이 많아 잠시 막혔습니다(429). 잠시 뒤 다시 누릅니다."
        return f"Solar가 답하지 못했습니다(상태 코드 {code}). 잠시 뒤 다시 누릅니다."
    return "Solar에 연결하지 못했습니다. 인터넷 연결을 확인하고 다시 누릅니다."


def run_feature(feature, *inputs):
    """Solar 기능에만 API 키 확인, 진행 표시, 오류 안내를 적용합니다."""
    if feature is feature_2:
        disclosure = inputs[0] if inputs else None
        body = disclosure.get("body") if isinstance(disclosure, dict) else None
        if not isinstance(body, str) or not body.strip():
            st.info("공시를 선택해 주세요.")
            return None
    elif feature is feature_4:
        disclosure = inputs[0] if inputs else None
        body = inputs[1] if len(inputs) > 1 else ""
        selection = feature_3(disclosure)
        if selection["status"] != "ok":
            st.info(selection["message"])
            return None
        if not isinstance(body, str) or not body.strip():
            st.info("공시를 선택해 주세요.")
            return None
        if body.strip() != selection["disclosure"]["body"].strip():
            st.warning("시연 버전에서는 선택한 가상 공시 본문만 요약할 수 있습니다.")
            return None

    if not os.getenv("UPSTAGE_API_KEY"):
        st.warning("API 키가 없어 공시 요약을 요청하지 않았습니다. " + KEY_HELP)
        return None
    try:
        with st.spinner("Solar가 공시를 다섯 줄로 요약하고 있습니다"):
            return feature(*inputs)
    except (KeyError, IndexError, ValueError):
        st.error("Solar가 예상과 다른 응답을 돌려줬습니다. 잠시 뒤 다시 누릅니다.")
    except requests.RequestException as error:
        st.error(error_text(error))
    return None


def main():
    load_dotenv(".env", override=True)

    # 바꿀 자리: 화면 글(제목, 설명, 입력 칸 이름, 버튼 글자, 안내 문장)
    st.set_page_config(page_title="피어 트래커", page_icon="📊", layout="wide")
    st.title("피어 트래커")
    st.write("DEMO01 투자 대상과 비교기업 9곳의 가상 기업 정보와 멀티플 추이를 확인합니다.")
    st.info("시연용 가상 데이터입니다. 실제 기업 자료나 투자 판단에 사용할 수 없습니다.")

    code = st.text_input("투자 대상 종목 코드", value=TARGET_CODE, help="시연 버전의 투자 대상은 DEMO01입니다.")
    if st.button("기업 자료 조회", type="primary"):
        if not code.strip():
            st.session_state.pop("peer_tracker_result", None)
            st.info("종목 코드 입력 칸이 비어 있습니다. DEMO01을 입력해 주세요.")
        else:
            st.session_state["peer_tracker_result"] = feature_1(code)

    result = st.session_state.get("peer_tracker_result")
    if result:
        if result["status"] != "ok":
            st.warning(result["message"])
        else:
            target = result["target"]
            st.subheader(f"투자 대상: {target['name']} ({target['code']})")
            st.caption(result["demo_label"])

            st.markdown("#### 비교기업 9곳")
            peer_columns = st.columns(3)
            for index, peer in enumerate(result["peers"]):
                peer_columns[index % 3].write(f"{peer['code']} · {peer['name']} · {peer['industry']}")

            st.markdown("#### 멀티플 추이")
            st.caption("2021–2025년 가상 자료입니다. 비교기업 평균은 비교기업 9곳만 계산하고 투자 대상은 제외합니다.")
            for metric in ("PER", "PBR", "PSR"):
                st.markdown(f"**{metric}**")
                chart_data = build_metric_chart_data(result, metric)
                st.line_chart(chart_data, width="stretch")

            st.markdown("#### 예시 공시 확인")
            selected_disclosure = st.selectbox(
                "확인할 공시",
                options=result["announcements"],
                index=None,
                placeholder="공시를 선택해 주세요.",
                format_func=lambda item: f"{item['date']} · {item['title']}",
                key="peer_tracker_disclosure",
            )

            summary_body = ""
            if selected_disclosure is not None:
                disclosure_result = feature_3(selected_disclosure)
                if disclosure_result["status"] == "ok":
                    disclosure = disclosure_result["disclosure"]
                    st.markdown(f"**{disclosure['title']}**")
                    st.caption(f"공시일: {disclosure['date']} · {disclosure_result['demo_label']}")
                    st.markdown(f"[시연용 예시 링크]({disclosure['url']})")
                    summary_body = st.text_area(
                        "공시 본문",
                        value=disclosure["body"],
                        key=f"peer_tracker_summary_body_{disclosure['url']}",
                        help="선택한 가상 공시 본문을 확인할 수 있습니다. 다른 내용을 입력하면 요약하지 않습니다.",
                    )
            else:
                st.info("공시를 선택해 주세요.")

            if st.button("공시 다섯 줄 요약", key="peer_tracker_summarize"):
                summary_result = run_feature(feature_4, selected_disclosure, summary_body)
                if summary_result and summary_result["status"] == "ok":
                    st.markdown("#### 공시 다섯 줄 요약")
                    st.text(summary_result["summary"])


if __name__ == "__main__":
    main()
