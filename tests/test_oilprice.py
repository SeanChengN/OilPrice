"""Offline parser regressions; no Home Assistant runtime required."""

import importlib.util
from pathlib import Path
import sys
import types
import unittest



ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / "oilprice"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


package = types.ModuleType("oilprice_parser_test")
package.__path__ = [str(INTEGRATION)]
sys.modules[package.__name__] = package
api = load_module("oilprice_parser_test.api", INTEGRATION / "api.py")


NEXT_TIME = "下次国内成品油价调整窗口时间为2026年12月10日24时"
LATEST_TIPS = (
    "2026年12月7日今日油价涨跌最新消息：预计油价上调40元/吨，"
    + NEXT_TIME + "（2026年12月11日0点）。"
)
NOTICE = (
    "<p>11月26日油价调整最新消息：92号汽油下跌0.35元/升。</p>"
    "<h2>浙江油价调整最新消息</h2><p>"
    + LATEST_TIPS.replace("上调40元/吨", "<strong>上调40元/吨</strong>") + "</p>"
)


def vertical_html(values=("7.11", "7.22", "7.33", "7.44"), tbody=True):
    labels = ("92号汽油", "95号汽油", "98号汽油", "0号柴油")
    rows = "<tr><th>品名</th><th>价格</th><th>单位</th></tr>"
    rows += "".join(
        f"<tr><td>{label}</td><td>{value}</td><td>元/升</td></tr>"
        for label, value in zip(labels, values)
    )
    rows += "<tr><td>-10号柴油</td><td>9.99</td><td>元/升</td></tr>"
    if tbody:
        rows = "<tbody>" + rows + "</tbody>"
    return '<table class="bx">' + rows + "</table>" + NOTICE


class ParserTests(unittest.TestCase):
    def test_vertical_layout_with_and_without_tbody(self):
        for tbody in (True, False):
            with self.subTest(tbody=tbody):
                state, entries = api.parse_oilprice(vertical_html(tbody=tbody))
                self.assertEqual(state, NEXT_TIME)
                self.assertEqual(
                    {key: entries[key] for key in api.FUEL_KEYS},
                    dict(zip(api.FUEL_KEYS, ("7.11", "7.22", "7.33", "7.44"))),
                )

    def test_horizontal_gasoline_and_diesel_tables(self):
        html = """
        <table class="bx"><thead><tr><th colspan="4">今日汽油价格（元/升）</th></tr></thead>
        <tbody><tr><th>89号汽油</th><th>92号汽油</th><th>95号汽油</th><th>98号汽油</th></tr>
        <tr><td>-</td><td>7.11</td><td>7.22</td><td>7.33</td></tr></tbody></table>
        <table class="bx"><tr><th>0号柴油</th><th>-10号柴油</th></tr>
        <tr><td>7.44</td><td>9.99</td></tr></table>
        """
        _, entries = api.parse_oilprice(html + NOTICE)
        self.assertEqual([entries[k] for k in api.FUEL_KEYS], ["7.11", "7.22", "7.33", "7.44"])

    def test_first_province_row_is_not_replaced_by_city_or_history(self):
        html = """
        <table class="bx"><tr><th>调整日期</th><th>92号汽油</th><th>95号汽油</th></tr>
        <tr><td>2026-11-26</td><td>0.35</td><td>0.37</td></tr></table>
        <table class="bx"><tr><td colspan="5">测试省今日油价查询（元/升）</td></tr>
        <tr><th>地区</th><th>92号汽油</th><th>95号汽油</th><th>98号汽油</th><th>0号柴油</th></tr>
        <tr><td>测试省</td><td>7.11</td><td>7.22</td><td>-</td><td>7.44</td></tr>
        <tr><td>测试市</td><td>8.11</td><td>8.22</td><td>8.33</td><td>8.44</td></tr></table>
        """
        _, entries = api.parse_oilprice(html + NOTICE)
        self.assertEqual([entries[k] for k in api.FUEL_KEYS], ["7.11", "7.22", None, "7.44"])

    def test_missing_grades_are_null(self):
        _, entries = api.parse_oilprice(vertical_html(("7.11", "-", "", "—")))
        self.assertEqual([entries[k] for k in api.FUEL_KEYS], ["7.11", None, None, None])

    def test_city_comparison_does_not_fill_absent_vertical_grade(self):
        html = vertical_html().replace(
            "<tr><td>98号汽油</td><td>7.33</td><td>元/升</td></tr>", ""
        )
        html += """
        <table class="bx"><tr><th>地区</th><th>92号汽油</th><th>98号汽油</th></tr>
        <tr><td>其他城市</td><td>8.11</td><td>8.33</td></tr></table>
        """
        _, entries = api.parse_oilprice(html)
        self.assertEqual(entries["92"], "7.11")
        self.assertIsNone(entries["98"])

    def test_no_prices_is_failure_even_with_news(self):
        for html in ("<h1>Not found</h1>", NOTICE, vertical_html(("-", "-", "-", "-"))):
            with self.subTest(html=html):
                with self.assertRaisesRegex(ValueError, "No valid fuel prices"):
                    api.parse_oilprice(html)

    def test_latest_news_wins_over_history_and_preserves_nested_text(self):
        _, entries = api.parse_oilprice(vertical_html())
        self.assertIn("今日油价涨跌最新消息", entries["tips_full"])
        self.assertEqual(entries["tips"], "预计油价上调40元/吨。")
        self.assertNotIn("11月26日", entries["tips_full"])

    def test_original_news_title_and_legacy_adjustment_sentence(self):
        html = vertical_html().replace("今日油价涨跌最新消息", "今日油价最新消息")
        html = html.replace(NEXT_TIME, "油价下次调价时间为2026年12月10日 24:00")
        state, entries = api.parse_oilprice(html)
        self.assertEqual(state, "油价下次调价时间为2026年12月10日 24:00")
        self.assertIn("今日油价最新消息", entries["tips_full"])

    def test_notice_missing_is_bounded_and_scripts_are_ignored(self):
        html = vertical_html().replace(NOTICE, "")
        html += "<script>今日油价最新消息：虚假新闻</script>"
        state, entries = api.parse_oilprice(html)
        self.assertEqual(state, "暂无调价时间信息")
        self.assertEqual(entries["tips"], api.NO_CONCISE_TIPS)
        self.assertIsNone(entries["tips_full"])

    def test_adjustment_without_punctuation_excludes_surrounding_page_content(self):
        html = "<div>下次油价12月10日24时调整</div>" + vertical_html().replace(NOTICE, "")
        state, _ = api.parse_oilprice(html + "<div>无关内容</div>" * 100)
        self.assertEqual(state, "下次油价12月10日24时调整")

    def test_chinese_page_encodings(self):
        for encoding in ("utf-8", "utf-8-sig", "gb18030"):
            with self.subTest(encoding=encoding):
                state, entries = api.parse_oilprice(vertical_html().encode(encoding))
                self.assertEqual(state, NEXT_TIME)
                self.assertEqual(entries["92"], "7.11")

    def test_region_alias_and_shanxi_remain_distinct(self):
        self.assertEqual(api.region_url("shanxi-3"), "https://www.huangjinjiage.cn/oil/shanxisheng.html")
        self.assertEqual(api.region_url("shanxi"), "https://www.huangjinjiage.cn/oil/shanxi.html")
        self.assertEqual(api.region_url("zhejiang"), "https://www.huangjinjiage.cn/oil/zhejiang.html")


if __name__ == "__main__":
    unittest.main()
