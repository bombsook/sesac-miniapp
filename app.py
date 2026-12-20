# 미니 앱: Yahoo Finance에서 글로벌 기업 정보를 조회합니다.
# 실행: uv run streamlit run app.py
import math
import os
import hashlib

import streamlit as st
from dotenv import load_dotenv

from competitor_recommender import CompetitorRecommendations, recommend_competitors
from private_company_recommender import (
    PrivateCompanySearchError,
    recommend_private_company_competitors,
)
from rag import answer_question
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


def _private_company_signature(company_name, country, website, description):
    value = "\n".join((company_name, country, website, description))
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def render_private_company_recommendations():
    st.subheader("비상장 기업 경쟁사 찾기")
    st.caption(
        "상장 티커 없이 기업명과 사업 설명으로 웹을 검색합니다. "
        "한국어 설명은 영어 검색어로 확장하고, 검색 결과 링크를 분류 근거로 함께 보여 줍니다."
    )
    with st.form("private_company_research_form"):
        company_name = st.text_input("기업명", key="private_company_name")
        country = st.text_input("주요 시장 또는 국가", value="대한민국", key="private_company_country")
        website = st.text_input(
            "기업 웹사이트 (선택)",
            placeholder="예: https://example.com",
            key="private_company_website",
        )
        description = st.text_area(
            "사업 설명 (웹사이트를 입력하면 선택)",
            height=140,
            key="private_company_description",
            help="제품·서비스, 주요 고객, 고객이 해결하려는 문제를 적어 주세요.",
        )
        submitted = st.form_submit_button("웹에서 경쟁사 찾기", type="primary")

    input_signature = _private_company_signature(company_name, country, website, description)
    result_key = "private_company_competitor_result"
    selection_key = "private_company_competitor_selection"

    if submitted:
        api_key = _upstage_api_key()
        if not api_key:
            st.warning("Solar API 키가 설정되어 있지 않아 검색어 번역과 추천을 할 수 없습니다.")
            st.session_state.pop(result_key, None)
        elif not company_name.strip():
            st.info("기업명을 입력해 주세요.")
            st.session_state.pop(result_key, None)
        elif not website.strip() and not description.strip():
            st.info("기업 웹사이트나 사업 설명 중 하나를 입력해 주세요.")
            st.session_state.pop(result_key, None)
        else:
            with st.spinner("검색어를 번역하고 웹 자료를 모아 경쟁사를 분석하고 있습니다"):
                try:
                    research = recommend_private_company_competitors(
                        company_name=company_name,
                        country=country,
                        website=website,
                        business_description=description,
                        api_key=api_key,
                    )
                    recommendations = research["recommendations"]
                    st.session_state[result_key] = {
                        "signature": input_signature,
                        "research": research,
                    }
                    st.session_state[selection_key] = [
                        f"{candidate.company_name} · {candidate.relationship}"
                        for candidate in recommendations.candidates
                        if candidate.relationship in {"직접 경쟁사", "인접 경쟁사"}
                    ]
                except PrivateCompanySearchError as error:
                    st.session_state.pop(result_key, None)
                    st.error(str(error))
                except Exception:
                    st.session_state.pop(result_key, None)
                    st.error("경쟁사 검색에 실패했습니다. API 설정과 네트워크 연결을 확인해 주세요.")

    saved_result = st.session_state.get(result_key)
    if not saved_result or saved_result["signature"] != input_signature:
        return

    research = saved_result["research"]
    recommendations = research["recommendations"]
    sources_by_id = {source["id"]: source for source in research["sources"]}
    st.markdown("##### 추천 후보와 근거")
    if recommendations.candidates:
        st.dataframe(
            [
                {
                    "기업": candidate.company_name,
                    "관계": candidate.relationship,
                    "제품·서비스": candidate.offering_overlap,
                    "고객·수요": candidate.customer_need_overlap,
                    "수익 방식·가치사슬": candidate.business_model_or_value_chain,
                    "판단 근거": candidate.rationale,
                    "출처 ID": ", ".join(candidate.evidence_ids) or "검색 근거 연결 없음",
                }
                for candidate in recommendations.candidates
            ],
            hide_index=True,
            alt="비상장 기업의 경쟁사 추천과 웹 검색 근거",
        )
    else:
        st.info("검색 결과에서 분류할 경쟁사 후보를 찾지 못했습니다. 설명이나 웹사이트를 보완해 다시 검색해 주세요.")

    direct_and_adjacent = [
        candidate
        for candidate in recommendations.candidates
        if candidate.relationship in {"직접 경쟁사", "인접 경쟁사"}
    ]
    if direct_and_adjacent:
        options = [
            f"{candidate.company_name} · {candidate.relationship}"
            for candidate in direct_and_adjacent
        ]
        selected = st.multiselect(
            "비교 목록에 넣을 경쟁사",
            options=options,
            accept_new_options=True,
            key=selection_key,
            help="추천 항목을 빼거나 목록에 없는 기업명을 직접 추가할 수 있습니다.",
        )
        if selected:
            st.markdown("##### 현재 경쟁사 목록")
            st.write(" · ".join(selected))

    with st.expander("자동 번역 검색어와 웹 검색 근거"):
        st.caption("검색용 영문 기업명")
        st.write(research["english_company_name"])
        st.caption("영어 번역 사업 설명")
        st.write(research["translated_business_description"])
        st.caption("사용한 검색어")
        for query in research["search_queries"]:
            st.write(f"- {query}")
        st.caption("검색된 페이지에서 관련 문단을 추출해 사용합니다. 추출이 막힌 페이지는 검색 스니펫을 대신 씁니다.")
        for source in research["sources"]:
            st.text(f"[{source['id']}] {source['title']}")
            st.caption(source["method"])
            if source["retrieved_excerpt"]:
                st.caption(source["retrieved_excerpt"])
            st.link_button(f"{source['id']} 원문 열기", source["url"])

    invalid_evidence_ids = {
        evidence_id
        for candidate in recommendations.candidates
        for evidence_id in candidate.evidence_ids
        if evidence_id not in sources_by_id
    }
    if invalid_evidence_ids:
        st.warning("일부 출처 ID를 검색 결과와 연결하지 못했습니다. 원문 목록을 확인해 주세요.")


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


def render_rag_questions():
    st.subheader("비교기업 근거 질문")
    st.caption(
        "Shopify, BigCommerce, Stripe의 공개 제품 설명을 정리한 시연 문서에서 답을 찾습니다. "
        "현재 시세나 문서에 없는 기업 정보는 답할 수 없습니다."
    )
    with st.form("rag_question_form"):
        question = st.text_input(
            "문서에 질문하기",
            placeholder="BigCommerce를 직접 경쟁 후보로 보는 근거는 무엇인가요?",
            key="rag_question",
        )
        submitted = st.form_submit_button("근거 찾아 답변하기", type="primary")

    if submitted:
        question = question.strip()
        if not question:
            st.info("질문을 입력해 주세요.")
            st.session_state.pop("rag_answer", None)
        else:
            try:
                database_url = os.getenv("SUPABASE_DB_URL") or str(st.secrets.get("SUPABASE_DB_URL", ""))
            except Exception:
                database_url = os.getenv("SUPABASE_DB_URL", "")
            api_key = _upstage_api_key()
            if not database_url or not api_key:
                missing = []
                if not database_url:
                    missing.append("SUPABASE_DB_URL")
                if not api_key:
                    missing.append("UPSTAGE_API_KEY")
                st.warning("문서 검색 연결 정보가 없습니다: " + ", ".join(missing))
                st.session_state.pop("rag_answer", None)
            else:
                with st.spinner("문서에서 관련 문단을 찾고 있습니다"):
                    try:
                        st.session_state["rag_answer"] = answer_question(database_url, api_key, question)
                    except Exception:
                        st.session_state.pop("rag_answer", None)
                        st.error("문서 검색에 실패했습니다. 데이터베이스와 API 연결 상태를 확인해 주세요.")

    result = st.session_state.get("rag_answer")
    if result:
        st.write(result.answer)
        if result.evidence:
            st.markdown("#### 답변 근거")
            for evidence in result.evidence:
                with st.container(border=True):
                    st.markdown(f"**{evidence.label}**")
                    st.write(evidence.content)
                    if evidence.source_url:
                        st.link_button("원문 확인", evidence.source_url)


def main():
    load_dotenv(".env", override=False)
    # 바꿀 자리: 화면 글(제목, 설명, 입력 칸 이름, 버튼 글자, 안내 문장)
    st.set_page_config(page_title="글로벌 기업 데이터 조회", page_icon="📊", layout="wide")
    st.title("기업 데이터 및 경쟁사 탐색")
    st.write("상장기업 자료를 조회하거나 비상장 기업의 경쟁사를 검색할 수 있습니다.")
    listed_tab, private_tab, rag_tab = st.tabs(
        ["상장기업 조회", "비상장기업 경쟁사 검색", "비교기업 근거 질문"]
    )
    with listed_tab:
        render_global_yahoo_data()
    with private_tab:
        render_private_company_recommendations()
    with rag_tab:
        render_rag_questions()


if __name__ == "__main__":
    main()
