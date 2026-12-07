import unittest
from unittest.mock import patch

import pandas as pd

import app


class PeerTrackerTests(unittest.TestCase):
    def test_target_lookup_returns_nine_peers_and_demo_disclosure(self):
        result = app.feature_1("DEMO01")

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["target"]["code"], "DEMO01")
        self.assertEqual(len(result["peers"]), 9)
        self.assertTrue(result["announcements"])
        self.assertTrue(all(item["url"].startswith("https://example.com/") for item in result["announcements"]))

    def test_unknown_code_returns_not_found(self):
        result = app.feature_1("DEMO11")

        self.assertEqual(result["status"], "not_found")

    def test_unrelated_text_returns_unsupported(self):
        result = app.feature_1("오늘 날씨 알려줘")

        self.assertEqual(result["status"], "unsupported")

    def test_metric_chart_data_has_ten_companies_and_peer_average(self):
        result = app.feature_1("DEMO01")
        chart = app.build_metric_chart_data(result, "PER")

        self.assertIsInstance(chart, pd.DataFrame)
        self.assertEqual(len(chart.columns), 11)
        self.assertIn("비교기업 평균", chart.columns)
        expected_average = sum(company["metrics"]["PER"][0] for company in result["peers"]) / 9
        self.assertAlmostEqual(chart.loc[2021, "비교기업 평균"], expected_average)

    def test_disclosure_summary_has_exactly_five_lines(self):
        disclosure = {"title": "시연 공시", "body": "가상 공시 본문", "url": "https://example.com/disclosures/DEMO01-01"}
        fake_response = {"choices": [{"message": {"content": "첫째 줄\n둘째 줄\n셋째 줄\n넷째 줄\n다섯째 줄"}}]}

        with patch("app.chat", return_value=fake_response) as mocked_chat:
            result = app.feature_2(disclosure)

        self.assertEqual(len(result["summary"].splitlines()), 5)
        self.assertEqual(result["url"], disclosure["url"])
        self.assertIn("가상 공시 본문", mocked_chat.call_args.args[0][1]["content"])

    def test_empty_disclosure_shows_selection_prompt_without_api_key_or_solar(self):
        with (
            patch("app.os.getenv", return_value=None),
            patch("app.st.info") as show_info,
            patch("app.st.warning") as show_warning,
            patch("app.chat") as mocked_chat,
        ):
            result = app.run_feature(app.feature_2, {"title": "", "body": "  ", "url": ""})

        self.assertIsNone(result)
        show_info.assert_called_once_with("공시를 선택해 주세요.")
        show_warning.assert_not_called()
        mocked_chat.assert_not_called()


if __name__ == "__main__":
    unittest.main()
