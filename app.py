# 미니 앱: Yahoo Finance에서 글로벌 기업 정보를 조회합니다.
# 실행: uv run streamlit run app.py
import math

import streamlit as st

from yahoo_data import YahooDataError, load_global_company, search_global_companies

# 바꿀 자리: 핵심 기능과 화면. 글로벌 기업 정보 조회를 다룹니다.
def format_number(value, suffix=""):
    if value is None:
        return "자료 없음"
    try:
        number = float(value)
        return f"{number:,.2f}{suffix}" if math.isfinite(number) else "자료 없음"
    except (TypeError, ValueError):
        return "자료 없음"


def render_global_yahoo_data():
    with st.container(border=True):
        st.subheader("글로벌 기업 조회 · Yahoo Finance")
        st.caption(
            "회사명이나 티커를 검색한 뒤 거래소 상장 종목을 선택하세요. "
            "주가는 최근 5년 월별 조정 종가이며, 배수는 Yahoo Finance가 제공하는 값입니다."
        )
        st.warning(
            "로컬 시제품 전용입니다. yfinance는 Yahoo의 비공식 인터페이스이며, "
            "자료의 제공 범위와 최신성은 종목마다 다를 수 있습니다."
        )

        with st.form("global_company_search"):
            query = st.text_input(
                "회사명 또는 티커",
                placeholder="예: Apple, Samsung Electronics, Toyota, AAPL",
            )
            search_clicked = st.form_submit_button("회사 검색", type="primary")

        if search_clicked:
            st.session_state.pop("global_yahoo_company", None)
            if not query.strip():
                st.session_state.pop("global_yahoo_search_results", None)
                st.info("회사명이나 티커를 입력해 주세요.")
            else:
                with st.spinner("글로벌 상장 종목을 검색하고 있습니다"):
                    try:
                        st.session_state["global_yahoo_search_results"] = search_global_companies(query)
                    except YahooDataError as error:
                        st.session_state.pop("global_yahoo_search_results", None)
                        st.error(str(error))

        results = st.session_state.get("global_yahoo_search_results", [])
        if "global_yahoo_search_results" in st.session_state and not results:
            st.info("회사 검색 결과가 없습니다. 티커나 다른 회사 이름으로 다시 검색해 주세요.")
        if results:
            symbol_by_label = {
                f"{item['name']} · {item['symbol']} · {item['exchange']}": item["symbol"]
                for item in results
            }
            selected_label = st.selectbox("조회할 상장 종목", list(symbol_by_label))
            selected_symbol = symbol_by_label[selected_label]
            if st.button("선택 기업 자료 불러오기", key="load_global_yahoo_company"):
                st.session_state.pop("global_yahoo_company", None)
                with st.spinner("가격·기업 정보·평가 배수를 가져오고 있습니다"):
                    try:
                        st.session_state["global_yahoo_company"] = load_global_company(selected_symbol)
                    except YahooDataError as error:
                        st.error(str(error))

        company = st.session_state.get("global_yahoo_company")
        if company and results and company["profile"]["symbol"] != selected_symbol:
            company = None
        if not company:
            return

        profile = company["profile"]
        current = company["current_valuation"]
        currency = profile["currency"]
        st.markdown(f"#### {profile['name']} ({profile['symbol']})")
        st.caption(
            f"{profile['country']} · {profile['exchange']} · 통화 {currency} · "
            f"최근 가격 기준일 {company['last_price_date']}"
        )
        if profile["sector"] or profile["industry"]:
            st.caption(" · ".join(item for item in (profile["sector"], profile["industry"]) if item))

        metric_columns = st.columns(4)
        metric_columns[0].metric("최근 조정 종가", f"{company['last_price']:,.2f} {currency}")
        metric_columns[1].metric("시가총액", format_number(profile["market_cap"], f" {currency}"))
        metric_columns[2].metric(
            "PER",
            format_number(current.get("PER", profile["trailing_pe"]), "배"),
        )
        metric_columns[3].metric("P/B · P/S", f"{format_number(current.get('P/B'))} · {format_number(current.get('P/S'))}")

        st.markdown("##### 주가 추이")
        st.line_chart(company["prices"], alt=f"{profile['name']} 최근 5년 월별 조정 종가")

        ratios = company["valuation_history"]
        st.markdown("##### 연도별 평가 배수")
        st.caption("PER·P/S·P/B는 Yahoo Finance 제공값입니다. 음수 실적 등은 값이 비어 있을 수 있습니다.")
        if ratios.empty:
            st.info("Yahoo Finance에서 연도별 평가 배수를 제공하지 않습니다.")
        else:
            for metric in ("PER", "P/S", "P/B"):
                if metric in ratios.columns:
                    series = ratios[metric].dropna()
                    if not series.empty:
                        st.line_chart(series, alt=f"{profile['name']} 연도별 {metric} 평가 배수")
            st.dataframe(ratios, alt=f"{profile['name']} 연도별 평가 배수")

        st.markdown("##### 조회 가능한 SEC 공시")
        st.caption("SEC 공시는 미국 제출 기업 중심입니다. 다른 국가의 현지 공시는 Yahoo Finance에서 빠질 수 있습니다.")
        filings = company["filings"]
        if filings:
            for filing in filings[:10]:
                label = " · ".join(value for value in (filing["date"], filing["title"]) if value)
                st.link_button(label or "SEC 공시 원문", filing["url"], width="stretch")
        else:
            st.info("이 종목에 대해 Yahoo Finance가 제공하는 SEC 공시 목록이 없습니다.")

        st.link_button("Yahoo Finance 종목 페이지", company["yahoo_url"])
        if profile["website"].startswith(("https://", "http://")):
            st.link_button("기업 웹사이트", profile["website"])


def main():
    # 바꿀 자리: 화면 글(제목, 설명, 입력 칸 이름, 버튼 글자, 안내 문장)
    st.set_page_config(page_title="글로벌 기업 데이터 조회", page_icon="📊", layout="wide")
    st.title("글로벌 기업 데이터 조회")
    st.write("회사명이나 티커를 검색해 글로벌 상장 기업의 시세와 평가 지표를 확인합니다.")
    render_global_yahoo_data()


if __name__ == "__main__":
    main()
