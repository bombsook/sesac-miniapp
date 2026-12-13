"""Yahoo Finance 로컬 시제품 조회 계층."""

from __future__ import annotations

import re
from urllib.parse import quote

import pandas as pd
import streamlit as st
import yfinance as yf


class YahooDataError(Exception):
    """Yahoo Finance 조회 오류를 화면에 안전하게 전달합니다."""


def _normalize_company_name(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9가-힣]+", " ", value.casefold()).strip()
    suffixes = {
        "inc", "incorporated", "corp", "corporation", "co", "company",
        "ltd", "limited", "plc", "group", "holdings", "holding",
    }
    parts = normalized.split()
    while parts and parts[-1].rstrip(".") in suffixes:
        parts.pop()
    return " ".join(parts)


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def search_global_companies(query: str) -> list[dict]:
    normalized = query.strip()
    if not normalized:
        return []
    try:
        quotes = yf.Search(
            normalized,
            max_results=10,
            news_count=0,
            lists_count=0,
            include_cb=False,
        ).quotes
    except Exception as error:
        raise YahooDataError("Yahoo Finance에서 기업 검색 결과를 가져오지 못했습니다.") from error

    results = []
    for item in quotes or []:
        if item.get("quoteType") not in {"EQUITY"}:
            continue
        symbol = item.get("symbol")
        if not symbol:
            continue
        results.append(
            {
                "symbol": symbol,
                "name": item.get("longname") or item.get("shortname") or symbol,
                "exchange": item.get("exchDisp") or item.get("exchange") or "거래소 정보 없음",
                "quote_type": item.get("quoteType", ""),
            }
        )
    return results


def verify_competitor_candidate(company_name: str, ticker: str = "") -> dict:
    """Yahoo Finance에서 후보를 조회하고 확인 상태를 돌려줍니다.

    검색 실패나 미조회는 사업 유사성 분류에서 후보를 제외하는 이유로 쓰지 않습니다.
    """
    query = ticker.strip() or company_name.strip()
    if not query:
        return {"status": "확인할 기업명이나 티커가 없습니다.", "matches": []}

    if ticker.strip():
        try:
            results = search_global_companies(query)
        except YahooDataError:
            results = []
        symbol_match = next(
            (item for item in results if item["symbol"].casefold() == ticker.strip().casefold()),
            None,
        )
        if symbol_match:
            expected = _normalize_company_name(company_name)
            actual = _normalize_company_name(symbol_match["name"])
            status = "티커와 기업명 확인됨" if expected == actual else "티커 조회됨, 기업명 대조 필요"
            return {"status": status, "matches": [symbol_match]}

        try:
            name_results = search_global_companies(company_name)
        except YahooDataError:
            name_results = []
        if name_results:
            results = name_results
    else:
        try:
            results = search_global_companies(query)
        except YahooDataError:
            return {"status": "Yahoo Finance 조회 실패", "matches": []}

    expected_name = _normalize_company_name(company_name)
    exact_match = next(
        (
            item
            for item in results
            if _normalize_company_name(item["name"]) == expected_name
            or item["symbol"].casefold() == company_name.strip().casefold()
        ),
        None,
    )
    if exact_match:
        return {"status": "Yahoo Finance에서 종목 확인됨", "matches": [exact_match]}
    if results:
        return {"status": "검색 결과가 있어 사용자가 확인해야 합니다", "matches": results[:3]}
    return {"status": "Yahoo Finance에서 종목을 찾지 못했습니다", "matches": []}


def _valuation_history(valuation: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    measures = {
        "Trailing P/E": "PER",
        "Price/Sales": "P/S",
        "Price/Book": "P/B",
    }
    current = {}
    dated_values = {}
    if valuation is None or valuation.empty:
        return pd.DataFrame(columns=list(measures.values())), current

    for source_label, output_label in measures.items():
        if source_label not in valuation.index:
            continue
        for period, value in valuation.loc[source_label].items():
            if pd.isna(value):
                continue
            if period == "Current":
                current[output_label] = float(value)
                continue
            period_date = pd.to_datetime(str(period), errors="coerce")
            if pd.isna(period_date):
                continue
            dated_values.setdefault(period_date, {})[output_label] = float(value)

    history = pd.DataFrame.from_dict(dated_values, orient="index")
    if not history.empty:
        history.index.name = "기준일"
        history = history.sort_index()
    return history, current


@st.cache_data(ttl=30 * 60, show_spinner=False)
def load_global_company(symbol: str) -> dict:
    normalized = symbol.strip().upper()
    try:
        ticker = yf.Ticker(normalized)
        info = ticker.get_info()
        prices = ticker.history(
            period="5y",
            interval="1mo",
            auto_adjust=True,
            actions=False,
            timeout=20,
        )
        valuation = ticker.get_valuation_measures(freq="yearly", periods=5)
    except Exception as error:
        raise YahooDataError("Yahoo Finance에서 기업 자료를 가져오지 못했습니다. 잠시 뒤 다시 시도해 주세요.") from error

    if not info and prices.empty:
        raise YahooDataError("해당 종목 자료가 없습니다. 검색 결과에서 다른 거래소 상장 종목을 골라 주세요.")
    if prices.empty:
        raise YahooDataError("해당 종목의 과거 주가 자료를 찾지 못했습니다.")

    profile = {
        "name": info.get("longName") or info.get("shortName") or normalized,
        "symbol": normalized,
        "exchange": info.get("fullExchangeName") or info.get("exchange") or "거래소 정보 없음",
        "country": info.get("country") or "국가 정보 없음",
        "currency": info.get("currency") or "통화 정보 없음",
        "sector": info.get("sector") or "",
        "industry": info.get("industry") or "",
        "business_summary": info.get("longBusinessSummary") or "",
        "website": info.get("website") or "",
        "market_cap": info.get("marketCap"),
        "trailing_pe": info.get("trailingPE"),
    }

    close_column = "Close" if "Close" in prices.columns else prices.columns[0]
    price_history = prices[[close_column]].rename(columns={close_column: "종가"})
    price_history.index.name = "날짜"
    valuation_history, current_valuation = _valuation_history(valuation)

    filings = []
    try:
        raw_filings = ticker.get_sec_filings()
        if isinstance(raw_filings, dict):
            raw_filings = raw_filings.get("filings", [])
        for filing in raw_filings or []:
            url = filing.get("edgarUrl") or filing.get("url") or filing.get("link")
            if not url:
                continue
            filings.append(
                {
                    "date": str(filing.get("date") or filing.get("filingDate") or ""),
                    "title": filing.get("title") or filing.get("type") or "SEC 공시",
                    "url": url,
                }
            )
    except Exception:
        # Yahoo Finance에서 SEC 제출 문서를 제공하지 않는 티커도 있습니다.
        filings = []

    yahoo_url = f"https://finance.yahoo.com/quote/{quote(normalized, safe='.-^=')}/"
    return {
        "profile": profile,
        "prices": price_history,
        "valuation_history": valuation_history,
        "current_valuation": current_valuation,
        "filings": filings,
        "yahoo_url": yahoo_url,
        "last_price_date": price_history.index[-1].strftime("%Y-%m-%d"),
        "last_price": float(price_history["종가"].iloc[-1]),
    }
