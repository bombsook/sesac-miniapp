# 미니 앱: Yahoo Finance에서 글로벌 기업 정보를 조회합니다.
# 실행: uv run streamlit run app.py
import math
import os

import streamlit as st
from dotenv import load_dotenv

from competitor_recommender import CompetitorRecommendations, recommend_competitors
from yahoo_data import (
    YahooDataError,
    load_global_company,
    search_global_companies,
    verify_competitor_candidate,
)

# 바꿀 자리: 핵심 기능과 화면. 글로벌 기업 정보 조회를 다룹니다.
def format_number(value, suffix=""):
    if value is None:
        return "자료 없음"
    try:
        number = float(value)
        return f"{number:,.2f}{suffix}" if math.isfinite(number) else "자료 없음"
    except (TypeError, ValueError):
        return "자료 없음"


def _upstage_api_key():
    environment_key = os.getenv("UPSTAGE_API_KEY")
    if environment_key:
        return environment_key
    try:
        return str(st.secrets.get("UPSTAGE_API_KEY", ""))
    except Exception:
        return ""


def _candidate_rows(recommendations: CompetitorRecommendations):
    rows = []
    for candidate in recommendations.candidates:
        verification = verify_competitor_candidate(candidate.company_name, candidate.ticker)
        matches = verification["matches"]
        best_match = matches[0] if len(matches) == 1 else None
        rows.append(
            {
                "company_name": candidate.company_name,
                "ticker": candidate.ticker,
                "relationship": candidate.relationship,
                "offering_overlap": candidate.offering_overlap,
                "customer_need_overlap": candidate.customer_need_overlap,
                "business_model_or_value_chain": candidate.business_model_or_value_chain,
                "rationale": candidate.rationale,
                "yahoo_status": verification["status"],
                "resolved_name": best_match["name"] if best_match else "",
                "resolved_symbol": best_match["symbol"] if best_match else "",
                "resolved_exchange": best_match["exchange"] if best_match else "",
                "search_matches": matches,
            }
        )
    return rows


def render_competitor_recommendations(profile):
    with st.container(border=True):
        st.subheader("사업 설명 기반 경쟁사 추천")
        st.caption(
            "기업 설명을 MECE 기준으로 정리해 직접 경쟁사와 인접 경쟁사를 추천합니다. "
            "Yahoo Finance 조회는 티커 확인용이며, 확인되지 않은 기업도 사업 유사성만으로 제외하지 않습니다."
        )
        description_key = f"competitor_business_description_{profile['symbol']}"
        st.session_state.setdefault(description_key, profile.get("business_summary", ""))
        with st.form(f"competitor_recommendation_form_{profile['symbol']}"):
            st.text_area(
                "기업이 어떤 사업을 하는지 설명해 주세요",
                height=150,
                key=description_key,
                help="제품·서비스, 주요 고객, 고객이 해결하려는 문제를 적으면 추천 근거가 구체적입니다.",
            )
            submitted = st.form_submit_button("경쟁사 추천", type="primary")

        result_key = "competitor_recommendation_result"
        if submitted:
            description = st.session_state.get(description_key, "").strip()
            api_key = _upstage_api_key()
            if not description:
                st.info("기업의 사업 설명을 입력해 주세요.")
                st.session_state.pop(result_key, None)
            elif not api_key:
                st.warning("Solar API 키가 설정되어 있지 않아 경쟁사를 추천하지 못했습니다.")
                st.session_state.pop(result_key, None)
            else:
                with st.spinner("사업 유사성을 기준으로 경쟁사 후보를 분석하고 있습니다"):
                    try:
                        recommendations = recommend_competitors(
                            profile["name"], description, api_key
                        )
                        rows = _candidate_rows(recommendations)
                        st.session_state[result_key] = {
                            "symbol": profile["symbol"],
                            "rows": rows,
                        }
                        selection_key = f"competitor_selection_{profile['symbol']}"
                        st.session_state[selection_key] = [
                            f"{row['company_name']} ({row['resolved_symbol'] or row['ticker'] or '티커 미확인'}) · {row['relationship']}"
                            for row in rows
                            if row["relationship"] in {"직접 경쟁사", "인접 경쟁사"}
                        ]
                    except Exception:
                        st.session_state.pop(result_key, None)
                        st.error("경쟁사 추천에 실패했습니다. API 설정과 연결 상태를 확인해 주세요.")

        saved_result = st.session_state.get(result_key)
        if not saved_result or saved_result["symbol"] != profile["symbol"]:
            return

        rows = saved_result["rows"]
        direct_and_adjacent = [
            row for row in rows if row["relationship"] in {"직접 경쟁사", "인접 경쟁사"}
        ]
        if not rows:
            st.info("추천할 경쟁사 후보를 찾지 못했습니다. 사업 설명을 보완해 다시 시도해 주세요.")
            return

        st.markdown("##### 추천 후보와 MECE 판단 근거")
        st.dataframe(
            [
                {
                    "기업": row["company_name"],
                    "티커": row["resolved_symbol"] or row["ticker"] or "미확인",
                    "관계": row["relationship"],
                    "제품·서비스": row["offering_overlap"],
                    "고객·수요": row["customer_need_overlap"],
                    "수익 방식·가치사슬": row["business_model_or_value_chain"],
                    "판단 근거": row["rationale"],
                    "Yahoo Finance 확인": row["yahoo_status"],
                    "Yahoo 검색 후보": ", ".join(
                        f"{item['name']} ({item['symbol']})" for item in row["search_matches"]
                    ),
                }
                for row in rows
            ],
            hide_index=True,
            alt="사업 유사성과 Yahoo Finance 티커 확인 결과에 따른 경쟁사 후보",
        )

        if direct_and_adjacent:
            options = [
                f"{row['company_name']} ({row['resolved_symbol'] or row['ticker'] or '티커 미확인'}) · {row['relationship']}"
                for row in direct_and_adjacent
            ]
            selected = st.multiselect(
                "비교 목록에 넣을 경쟁사",
                options=options,
                accept_new_options=True,
                key=f"competitor_selection_{profile['symbol']}",
                help="추천 항목을 빼거나, 목록에 없는 기업명을 직접 추가할 수 있습니다.",
            )
            if selected:
                st.markdown("##### 현재 경쟁사 목록")
                st.write(" · ".join(selected))

        withheld = [
            row for row in rows if row["relationship"] in {"비관련", "근거 부족"}
        ]
        if withheld:
            with st.expander("비관련 또는 근거 부족으로 분류된 후보"):
                st.dataframe(
                    [
                        {
                            "기업": row["company_name"],
                            "관계": row["relationship"],
                            "판단 근거": row["rationale"],
                        }
                        for row in withheld
                    ],
                    hide_index=True,
                    alt="경쟁사 추천에서 제외하거나 검토를 보류한 후보와 사유",
                )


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

        render_competitor_recommendations(profile)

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
    load_dotenv(".env", override=False)
    # 바꿀 자리: 화면 글(제목, 설명, 입력 칸 이름, 버튼 글자, 안내 문장)
    st.set_page_config(page_title="글로벌 기업 데이터 조회", page_icon="📊", layout="wide")
    st.title("글로벌 기업 데이터 조회")
    st.write("회사명이나 티커를 검색해 글로벌 상장 기업의 시세와 평가 지표를 확인합니다.")
    render_global_yahoo_data()


if __name__ == "__main__":
    main()
