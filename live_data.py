"""삼성전자 실제 데이터 조회용 로컬 시제품 데이터 계층."""

from __future__ import annotations

from datetime import date
from math import ceil
from urllib.parse import unquote

import pandas as pd
import requests
import streamlit as st


DART_BASE_URL = "https://opendart.fss.or.kr/api"
FSC_STOCK_URL = "https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V2/getStockPriceInfo"
SAMSUNG_CORP_CODE = "00126380"
SAMSUNG_TICKER = "005930"
REQUEST_TIMEOUT = 20


class LiveDataError(Exception):
    """공공 데이터 API 응답을 화면에 안전하게 전달하기 위한 오류."""


def _get_json(url: str, params: dict) -> dict:
    try:
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as error:
        raise LiveDataError("데이터 제공 기관에 연결하지 못했습니다. 잠시 뒤 다시 확인해 주세요.") from error
    except ValueError as error:
        raise LiveDataError("데이터 제공 기관에서 읽을 수 없는 응답을 받았습니다.") from error


def _dart_rows(payload: dict) -> list[dict]:
    status = payload.get("status")
    if status == "013":
        return []
    if status != "000":
        raise LiveDataError("OpenDART 응답에 오류가 있습니다. 인증 정보와 이용 가능 여부를 확인해 주세요.")
    return payload.get("list", []) or []


@st.cache_data(ttl=3600, show_spinner=False)
def load_dart_disclosures(api_key: str, start_date: str, end_date: str) -> list[dict]:
    """삼성전자의 최근 공시 목록과 공식 DART 원문 링크를 가져옵니다."""
    payload = _get_json(
        f"{DART_BASE_URL}/list.json",
        {
            "crtfc_key": api_key,
            "corp_code": SAMSUNG_CORP_CODE,
            "bgn_de": start_date,
            "end_de": end_date,
            "page_no": 1,
            "page_count": 100,
            "sort": "date",
            "sort_mth": "desc",
        },
    )
    records = _dart_rows(payload)
    return [
        {
            "date": row.get("rcept_dt", ""),
            "title": row.get("report_nm", "제목 없음"),
            "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={row.get('rcept_no', '')}",
            "receipt_no": row.get("rcept_no", ""),
        }
        for row in records
        if row.get("rcept_no")
    ]


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def load_dart_annual_accounts(api_key: str, years: tuple[int, ...]) -> dict[int, list[dict]]:
    """연결 기준 삼성전자 사업보고서의 재무제표 계정을 가져옵니다."""
    results = {}
    for year in years:
        payload = _get_json(
            f"{DART_BASE_URL}/fnlttSinglAcntAll.json",
            {
                "crtfc_key": api_key,
                "corp_code": SAMSUNG_CORP_CODE,
                "bsns_year": str(year),
                "reprt_code": "11011",
                "fs_div": "CFS",
            },
        )
        results[year] = _dart_rows(payload)
    return results


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def load_fsc_daily_prices(api_key: str, start_date: str, end_date: str) -> list[dict]:
    """KRX 연계 주식시세정보에서 삼성전자 일별 종가와 시가총액을 가져옵니다."""
    url = FSC_STOCK_URL
    common_params = {
        "serviceKey": unquote(api_key),
        "beginBasDt": start_date,
        "endBasDt": end_date,
        "likeSrtnCd": SAMSUNG_TICKER,
        "numOfRows": 1000,
        "resultType": "json",
    }
    first_page = _get_json(url, {**common_params, "pageNo": 1})
    try:
        body = first_page["response"]["body"]
        total_count = int(body.get("totalCount", 0))
    except (KeyError, TypeError, ValueError) as error:
        raise LiveDataError("주식시세 응답 형식이 예상과 다릅니다. 인증 정보와 API 신청 상태를 확인해 주세요.") from error

    if first_page.get("response", {}).get("header", {}).get("resultCode") != "00":
        raise LiveDataError("주식시세 API 응답에 오류가 있습니다. 인증 정보와 API 신청 상태를 확인해 주세요.")

    pages = [first_page]
    for page_number in range(2, ceil(total_count / 1000) + 1):
        pages.append(_get_json(url, {**common_params, "pageNo": page_number}))

    records = []
    for page in pages:
        items = page.get("response", {}).get("body", {}).get("items", {}).get("item", [])
        if isinstance(items, dict):
            items = [items]
        records.extend(items or [])
    return records


def _number(value) -> float | None:
    if value is None:
        return None
    normalized = str(value).replace(",", "").strip()
    if normalized in {"", "-", "None"}:
        return None
    try:
        return float(normalized)
    except ValueError:
        return None


def _account_amount(rows: list[dict], account_ids: tuple[str, ...], names: tuple[str, ...]) -> float | None:
    for account_id in account_ids:
        for row in rows:
            if row.get("account_id") == account_id:
                amount = _number(row.get("thstrm_amount"))
                if amount is not None:
                    return amount
    for name in names:
        for row in rows:
            if row.get("account_nm", "").strip() == name:
                amount = _number(row.get("thstrm_amount"))
                if amount is not None:
                    return amount
    return None


def _fiscal_metrics(rows: list[dict]) -> dict[str, float | None]:
    revenue = _account_amount(
        rows,
        ("ifrs-full_Revenue", "ifrs-full_RevenueFromContractsWithCustomers"),
        ("매출액", "영업수익"),
    )
    net_income = _account_amount(
        rows,
        ("ifrs-full_ProfitLossAttributableToOwnersOfParent",),
        ("지배기업의 소유주에게 귀속되는 당기순이익", "지배기업 소유주에게 귀속되는 당기순이익"),
    )
    equity = _account_amount(
        rows,
        ("ifrs-full_EquityAttributableToOwnersOfParent",),
        ("지배기업 소유주지분", "지배기업의 소유주에게 귀속되는 자본"),
    )
    return {"revenue": revenue, "net_income": net_income, "equity": equity}


def build_annual_multiples(
    accounts_by_year: dict[int, list[dict]], price_records: list[dict], years: tuple[int, ...]
) -> pd.DataFrame:
    """각 연도 마지막 거래일 시가총액을 해당 사업연도 재무값과 비교합니다."""
    year_end_market_caps = {}
    for record in price_records:
        bas_dt = str(record.get("basDt", ""))
        if len(bas_dt) != 8 or not bas_dt.isdigit():
            continue
        year = int(bas_dt[:4])
        market_cap = _number(record.get("mrktTotAmt"))
        close = _number(record.get("clpr"))
        if year in years and market_cap and close:
            current = year_end_market_caps.get(year)
            if current is None or bas_dt > current["date"]:
                year_end_market_caps[year] = {"date": bas_dt, "market_cap": market_cap, "close": close}

    rows = []
    for year in years:
        price = year_end_market_caps.get(year)
        financials = _fiscal_metrics(accounts_by_year.get(year, []))
        market_cap = price["market_cap"] if price else None
        revenue = financials["revenue"]
        net_income = financials["net_income"]
        equity = financials["equity"]
        rows.append(
            {
                "연도": year,
                "PER": market_cap / net_income if market_cap and net_income and net_income > 0 else None,
                "PBR": market_cap / equity if market_cap and equity and equity > 0 else None,
                "PSR": market_cap / revenue if market_cap and revenue and revenue > 0 else None,
                "연말 종가(원)": price["close"] if price else None,
                "연말 시가총액(원)": market_cap,
                "재무제표 제출 여부": "연결 사업보고서" if financials["revenue"] is not None else "자료 없음",
                "가격 기준일": price["date"] if price else "자료 없음",
            }
        )
    return pd.DataFrame(rows).set_index("연도")


def date_range_for_recent_disclosures(today: date, days: int = 365) -> tuple[str, str]:
    start = date.fromordinal(today.toordinal() - days)
    return start.strftime("%Y%m%d"), today.strftime("%Y%m%d")
