"""Deterministic source/summary fixtures, without network or HA dependencies."""

import unittest

from test_oilprice import api, vertical_html
from oilprice_parser_test.const import source_settings

OLD_TIPS = "目前预计上调55元/吨(下跌0.04元/升-0.05元/升),大家相互转告油价变涨了。"
NEW_TIPS = (
    "2026年12月10日今日油价涨跌最新消息：国际油价下跌，WTI美国原油价格下跌0.23%到81.8美元/桶，"
    "布伦特原油价格下跌0.51%到89.6美元/桶，新一轮10个工作日统计周期，经过10个工作日统计，"
    "预计油价下调25元/吨，处于搁浅调整范围，本次国内成品油价调整窗口时间为2026年12月10日24时（2026年12月11日0点）。"
)


def old_html(tips=OLD_TIPS, missing=False, span=True):
    rows = "".join(
        f"<dl><dt>测试地区{key}#{'柴油' if key == '0' else '汽油'}</dt><dd>{value}</dd></dl>"
        for key, value in zip(("92", "95", "98", "0"), ("7.11", "7.22", "-" if missing else "9.99", "7.44"))
    )
    text = f"<span><strong>{tips}</strong></span>" if span else tips
    return (
        '<div id="youjiaCont"><div>无关广告</div><div id="youjia">' + rows
        + '</div><div><section>下次油价12月10日24时调整</section>' + text
        + '<script>虚假调价提示</script></div></div>'
    )


def new_html():
    return vertical_html().split("<p>")[0] + f"<p>{NEW_TIPS}</p>"


class SourceTests(unittest.TestCase):
    def test_old_source_prices_notice_and_full_text(self):
        state, attrs = api.parse_oilprice(old_html(), "qiyoujiage", "full")
        self.assertEqual(state, "下次油价12月10日24时调整")
        self.assertEqual([attrs[k] for k in api.FUEL_KEYS], ["7.11", "7.22", "9.99", "7.44"])
        self.assertEqual(attrs["tips"], OLD_TIPS)
        self.assertEqual(attrs["tips_full"], OLD_TIPS)

    def test_missing_grade_and_notice_markup_changes(self):
        _, attrs = api.parse_oilprice(old_html("预计油价下调100元/吨", missing=True, span=False), "qiyoujiage")
        self.assertIsNone(attrs["98"])
        self.assertEqual(attrs["tips"], "预计油价下调100元/吨。")
        self.assertNotIn("虚假", attrs["tips_full"])

    def test_old_source_no_notice_does_not_block_prices(self):
        html = old_html().split("<section>")[0] + "</div></div>"
        state, attrs = api.parse_oilprice(html, "qiyoujiage")
        self.assertEqual(state, "暂无调价时间信息")
        self.assertEqual(attrs["92"], "7.11")

    def test_new_current_adjustment_time_and_concise_conclusion(self):
        state, attrs = api.parse_oilprice(new_html())
        self.assertEqual(state, "本次国内成品油价调整窗口时间为2026年12月10日24时")
        self.assertEqual(attrs["tips"], "预计油价下调25元/吨，处于搁浅调整范围。")
        self.assertEqual(attrs["tips_full"], NEW_TIPS)
        self.assertNotIn("WTI", attrs["tips"])

    def test_full_mode_preserves_raw_tips(self):
        _, attrs = api.parse_oilprice(new_html(), tips_mode="full")
        self.assertEqual(attrs["tips"], attrs["tips_full"])
        self.assertEqual(attrs["tips"], NEW_TIPS)

    def test_conflicting_directions_are_not_corrected_or_hidden(self):
        _, attrs = api.parse_oilprice(old_html(), "qiyoujiage")
        self.assertEqual(attrs["tips"], api.CONFLICTING_TIPS)
        self.assertEqual(attrs["tips_full"], OLD_TIPS)

    def test_international_direction_does_not_conflict_with_domestic(self):
        self.assertEqual(api.concise_tips("国际油价下跌。预计油价上调150元/吨，处于搁浅调整范围。"), "预计油价上调150元/吨，处于搁浅调整范围。")
        self.assertEqual(api.concise_tips("预计国际油价上涨100元/吨。"), api.NO_CONCISE_TIPS)

    def test_no_domestic_conclusion_never_falls_back_to_long_text(self):
        for text in (None, "", "国际油价下跌，经过10个工作日统计。", "本次国内成品油价调整窗口时间为2026年12月10日24时。"):
            with self.subTest(text=text):
                self.assertEqual(api.concise_tips(text), api.NO_CONCISE_TIPS)

    def test_explicit_settlement_and_flat_wording(self):
        self.assertEqual(api.concise_tips("今晚汽油上涨420元/吨，柴油上涨400元/吨，下次国内调价另行通知。"), "今晚汽油上涨420元/吨，柴油上涨400元/吨。")
        self.assertEqual(api.concise_tips("本轮油价暂不调整。"), "暂不调整。")
        self.assertEqual(api.concise_tips("预计油价搁浅。"), "预计油价搁浅。")

    def test_price_ranges_are_preserved_instead_of_using_only_one_bound(self):
        for text in ("预计油价上涨0.14元/升-0.17元/升", "预计油价下调100-150元/吨"):
            self.assertEqual(api.concise_tips(text), text + "。")

    def test_source_specific_region_aliases(self):
        for region in ("shanxi-3", "shanxisheng", " SHANXI-3 "):
            self.assertEqual(api.region_url(region), "https://www.huangjinjiage.cn/oil/shanxisheng.html")
            self.assertEqual(api.region_url(region, "qiyoujiage"), "http://www.qiyoujiage.com/shanxi-3.shtml")
        self.assertEqual(api.region_url("shanxi", "qiyoujiage"), "http://www.qiyoujiage.com/shanxi.shtml")

    def test_old_source_encodings(self):
        for encoding in ("utf-8-sig", "gb18030"):
            with self.subTest(encoding=encoding):
                _, attrs = api.parse_oilprice(old_html().encode(encoding), "qiyoujiage")
                self.assertEqual(attrs["tips_full"], OLD_TIPS)

    def test_selected_source_is_not_auto_detected_or_mixed(self):
        for html, source in ((old_html(), "huangjinjiage"), (new_html(), "qiyoujiage")):
            with self.subTest(source=source):
                with self.assertRaisesRegex(ValueError, "No valid fuel prices"):
                    api.parse_oilprice(html, source)

    def test_invalid_source_or_mode_is_rejected(self):
        for source, mode in (("other", "concise"), ("qiyoujiage", "other")):
            with self.assertRaises(ValueError):
                api.parse_oilprice(old_html(), source, mode)
        with self.assertRaises(ValueError):
            api.region_url("zhejiang", "other")

    def test_settings_precedence_and_legacy_defaults(self):
        self.assertEqual(source_settings({}), ("huangjinjiage", "concise"))
        data = {"source": "qiyoujiage", "tips_mode": "full"}
        self.assertEqual(source_settings(data), ("qiyoujiage", "full"))
        self.assertEqual(source_settings(data, {"tips_mode": "concise"}), ("qiyoujiage", "concise"))
        self.assertEqual(source_settings(data, {"source": "huangjinjiage"}), ("huangjinjiage", "full"))
        with self.assertRaises(ValueError):
            source_settings({}, {"source": "other"})
