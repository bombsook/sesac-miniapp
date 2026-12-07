"""피어 트래커의 가상 시연 자료입니다. 실제 기업 자료가 아닙니다."""

TARGET_CODE = "DEMO01"
PEER_CODES = [f"DEMO{number:02d}" for number in range(2, 11)]
YEARS = [2021, 2022, 2023, 2024, 2025]


def _metrics(per, pbr, psr):
    return {"PER": per, "PBR": pbr, "PSR": psr}


COMPANIES = {
    "DEMO01": {
        "code": "DEMO01",
        "name": "가상기업 A",
        "industry": "가상 제조업",
        "demo": True,
        "metrics": _metrics([12.4, 13.1, 14.0, 13.6, 15.2], [1.1, 1.2, 1.3, 1.25, 1.4], [1.0, 1.1, 1.15, 1.2, 1.3]),
        "announcements": [
            {
                "title": "2025년 가상 설비 투자 계획 안내",
                "date": "2025-03-15",
                "body": (
                    "이 문서는 시연을 위해 만든 가상 공시입니다. 가상기업 A는 2025년 생산 설비 개선에 "
                    "예산 120억 원을 투입할 계획입니다. 회사는 단계별로 설비를 교체하고 생산 효율을 "
                    "높이겠다고 밝혔습니다. 투자는 2025년 하반기에 시작해 2026년까지 진행할 예정입니다. "
                    "재원은 보유 현금과 영업 현금흐름을 활용할 계획이며, 실제 투자 결과는 달라질 수 있습니다."
                ),
                "url": "https://example.com/disclosures/DEMO01-01",
                "demo": True,
            }
        ],
    },
    "DEMO02": {"code": "DEMO02", "name": "가상기업 B", "industry": "가상 제조업", "demo": True, "metrics": _metrics([10.2, 10.8, 11.5, 12.1, 12.7], [0.9, 0.95, 1.0, 1.05, 1.1], [0.8, 0.85, 0.9, 0.95, 1.0]), "announcements": []},
    "DEMO03": {"code": "DEMO03", "name": "가상기업 C", "industry": "가상 제조업", "demo": True, "metrics": _metrics([14.0, 14.5, 15.1, 15.8, 16.2], [1.2, 1.25, 1.3, 1.35, 1.4], [1.1, 1.15, 1.2, 1.25, 1.3]), "announcements": []},
    "DEMO04": {"code": "DEMO04", "name": "가상기업 D", "industry": "가상 소재업", "demo": True, "metrics": _metrics([8.5, 8.9, 9.4, 9.8, 10.1], [0.7, 0.72, 0.75, 0.78, 0.8], [0.65, 0.68, 0.7, 0.73, 0.75]), "announcements": []},
    "DEMO05": {"code": "DEMO05", "name": "가상기업 E", "industry": "가상 소재업", "demo": True, "metrics": _metrics([17.0, 17.8, 18.5, 19.2, 20.0], [1.8, 1.9, 2.0, 2.1, 2.2], [1.5, 1.6, 1.7, 1.8, 1.9]), "announcements": []},
    "DEMO06": {"code": "DEMO06", "name": "가상기업 F", "industry": "가상 서비스업", "demo": True, "metrics": _metrics([21.0, 20.5, 19.8, 19.0, 18.5], [2.4, 2.3, 2.2, 2.1, 2.0], [2.1, 2.0, 1.9, 1.8, 1.7]), "announcements": []},
    "DEMO07": {"code": "DEMO07", "name": "가상기업 G", "industry": "가상 서비스업", "demo": True, "metrics": _metrics([11.3, 11.7, 12.2, 12.8, 13.4], [1.0, 1.05, 1.1, 1.15, 1.2], [0.95, 1.0, 1.05, 1.1, 1.15]), "announcements": []},
    "DEMO08": {"code": "DEMO08", "name": "가상기업 H", "industry": "가상 기술업", "demo": True, "metrics": _metrics([25.0, 24.0, 23.0, 22.0, 21.0], [3.0, 2.9, 2.8, 2.7, 2.6], [3.5, 3.3, 3.1, 2.9, 2.7]), "announcements": []},
    "DEMO09": {"code": "DEMO09", "name": "가상기업 I", "industry": "가상 기술업", "demo": True, "metrics": _metrics([16.5, 17.0, 17.6, 18.2, 18.9], [1.5, 1.55, 1.6, 1.65, 1.7], [1.4, 1.45, 1.5, 1.55, 1.6]), "announcements": []},
    "DEMO10": {"code": "DEMO10", "name": "가상기업 J", "industry": "가상 유통업", "demo": True, "metrics": _metrics([9.2, 9.7, 10.1, 10.6, 11.0], [0.8, 0.82, 0.85, 0.88, 0.9], [0.7, 0.72, 0.75, 0.78, 0.8]), "announcements": []},
}
