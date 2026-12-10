"""Parse fuel prices without depending on Home Assistant.

Vertical table support follows cheny95/oilprice-for-homeassistant, commit
d8d591cf06f663e3e2e88f27548c621e9e85dc06 (GPL-3.0).
"""

import re

from bs4 import BeautifulSoup

from .const import (
    DEFAULT_SOURCE, DEFAULT_TIPS_MODE, SOURCES, SOURCE_QIYOUJIAGE, TIPS_MODES,
)

BASE_URL = "https://www.huangjinjiage.cn/oil/{region}.html"
FUEL_KEYS = ("92", "95", "98", "0")
_PLACEHOLDERS = ("", "-", "—", "--")
_LATEST_NEWS = re.compile(r"今日油价(?:涨跌)?最新消息[:：]")
_NEWS = re.compile(r"油价调整最新消息[:：]")
_ADJUSTMENT = re.compile(
    r"(?:(?:本次|下次)国内成品油价调整窗口时间[为:：]?|油价(?:本次|下次)调价时间[为:：]?|(?:本次|下次)油价)"
    r"\s*(?:\d{4}年)?\d{1,2}月\d{1,2}日"
    r"(?:\s*\d{1,2}(?:[:：]\d{2}|[时点]))?(?:调整)?"
)


def region_url(region: str, source: str = DEFAULT_SOURCE) -> str:
    """Translate legacy region aliases without changing saved configuration."""
    region = canonical_region(region)
    if source == SOURCE_QIYOUJIAGE:
        region = "shanxi-3" if region == "shanxisheng" else region
        return f"http://www.qiyoujiage.com/{region}.shtml"
    if source != DEFAULT_SOURCE:
        raise ValueError("Unsupported oil price source")
    return BASE_URL.format(region=region)


def canonical_region(region: str) -> str:
    """Normalize a region for endpoint selection and YAML entity identity."""
    region = region.strip().lower()
    return {"shanxi-3": "shanxisheng"}.get(region, region)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _fuel_key(text: str) -> str | None:
    text = re.sub(r"\s+", "", text)
    match = re.fullmatch(r"(92|95|98)(?:号|#)?汽油", text)
    if match:
        return match.group(1)
    if re.fullmatch(r"0(?:号|#)?柴油", text):
        return "0"
    return None


def _price(text: str) -> str | None:
    return text if re.fullmatch(r"\d+\.\d+", text) else None


def _extract_prices(soup: BeautifulSoup) -> dict[str, str | None]:
    prices = dict.fromkeys(FUEL_KEYS)
    seen = set()
    for table in soup.select("table.bx"):
        rows = [
            [_normalize(cell.get_text(" ", strip=True)) for cell in row.select("td, th")]
            for row in table.select("tr")
        ]
        # New layout: one named fuel per row, followed by price and unit.
        vertical = False
        for cells in rows:
            key = _fuel_key(cells[0]) if cells else None
            if key and len(cells) >= 2:
                value = _price(cells[1])
                if value is not None or cells[1] in _PLACEHOLDERS:
                    vertical = True
                    if key not in seen:
                        prices[key] = value
                        seen.add(key)
        if vertical:
            continue

        # Old layout: fuel headers followed by the province's first data row.
        # Do not read historical adjustments or fill gaps from later city rows.
        for index, cells in enumerate(rows):
            if any(re.search(r"日期|涨跌|调整|变化", cell) for cell in cells):
                continue
            keys = [_fuel_key(cell) for cell in cells]
            if not any(keys) or any(_price(cell) for cell in cells):
                continue
            if "地区" in cells and seen:
                # A later city comparison must not fill missing province grades.
                continue
            for data in rows[index + 1:]:
                if not any(
                    key and column < len(data) and _price(data[column]) is not None
                    for column, key in enumerate(keys)
                ):
                    continue
                for column, key in enumerate(keys):
                    if key and key not in seen:
                        prices[key] = _price(data[column]) if column < len(data) else None
                        seen.add(key)
                break
            if any(key in seen for key in keys if key):
                break
    return prices


def _parse_huangjinjiage(soup):
    """Read the newer source's tables and latest news paragraph."""
    prices = _extract_prices(soup)
    if not any(value is not None for value in prices.values()):
        raise ValueError("No valid fuel prices found on oil price page")

    paragraphs = [_normalize(p.get_text(" ", strip=True)) for p in soup.find_all("p")]
    lines = [_normalize(line) for line in soup.stripped_strings]
    tips = None
    for pattern in (_LATEST_NEWS, _NEWS):
        tips = next((text for text in paragraphs if pattern.search(text)), None)
        if tips is None:
            tips = next((text for text in lines if pattern.search(text)), None)
        if tips is not None:
            break

    page_text = _normalize(soup.get_text(" ", strip=True))
    adjustment = _ADJUSTMENT.search(tips or "") or _ADJUSTMENT.search(page_text)
    state = adjustment.group().strip() if adjustment else "暂无调价时间信息"
    return state, prices, tips


def _parse_qiyoujiage(soup):
    """Read legacy definition lists and the notice without positional indexes."""
    prices = dict.fromkeys(FUEL_KEYS)
    for dl in soup.select("#youjia > dl"):
        label, value = dl.find("dt"), dl.find("dd")
        if label is None or value is None:
            continue
        match = re.search(
            r"(?<![-\d])(92|95|98|0)(?:号|#)(汽油|柴油)",
            re.sub(r"\s+", "", label.get_text()),
        )
        if match and ((match[1] == "0") == (match[2] == "柴油")):
            prices[match[1]] = _price(_normalize(value.get_text()))
    notice = next((
        block for block in soup.select("#youjiaCont > div")
        if block.get("id") != "youjia"
        and re.search(r"调价|下次油价|本次油价|预计", block.get_text())
    ), None)
    text = _normalize(notice.get_text(" ", strip=True)) if notice else ""
    adjustment = _ADJUSTMENT.search(text)
    tips = None
    if notice:
        spans = [
            _normalize(span.get_text(" ", strip=True)) for span in notice.select("span")
            if re.search(r"预计|预期|预测|上调|下调|上涨|下跌|搁浅", span.get_text())
        ]
        tips = " ".join(spans) or (_ADJUSTMENT.sub("", text).strip() or None)
    state = adjustment.group().strip() if adjustment else "暂无调价时间信息"
    return state, prices, tips


_NUMBER = r"\d+(?:\.\d+)?"
_UNIT = r"元[/／](?:吨|升)"
_AMOUNT = (
    _NUMBER + r"\s*(?:" + _UNIT + r"\s*[-—至]\s*" + _NUMBER + r"\s*" + _UNIT
    + r"|[-—至]\s*" + _NUMBER + r"\s*" + _UNIT + r"|" + _UNIT + r")"
)
_DIRECTION = r"上调|上涨|上升|下调|下跌|下降"
_FORECAST = re.compile(
    r"(?:目前)?(?:预计|预期|预测)\s*(?:(?:国内|本轮)?油价)?\s*"
    r"(?:或将|将)?(?:" + _DIRECTION + r"|搁浅|不作调整|不做调整|维持不变)"
    r"(?:\s*" + _AMOUNT + r")?"
)
_DIRECTION_AMOUNT = re.compile(r"(" + _DIRECTION + r")\s*" + _AMOUNT)
_SETTLEMENT = re.compile(
    r"(?:今晚|本次|本轮)?(?:92号汽油|95号汽油|98号汽油|0号柴油|汽油|柴油)"
    r"(?:" + _DIRECTION + r")\s*" + _AMOUNT
)
_FLAT = re.compile(r"处于搁浅调整范围|(?:预计|预期)?(?:油价)?搁浅|不作调整|不做调整|维持不变|暂不调整")
NO_CONCISE_TIPS = "暂无简要调价提示，请查看完整提示"
CONFLICTING_TIPS = "原文涨跌表述不一致，请查看完整提示"


def concise_tips(tips: str | None) -> str:
    """Extract explicit domestic conclusions, never calculate or invent them."""
    if not tips:
        return NO_CONCISE_TIPS
    text = _normalize(tips)
    forecast = _FORECAST.search(text)
    if forecast:
        domestic = re.split(r"本次国内|下次国内|下次油价|国际油价|WTI|布伦特", text[forecast.start():])[0]
        directions = {
            "up" if match[1] in ("上调", "上涨", "上升") else "down"
            for match in _DIRECTION_AMOUNT.finditer(domestic)
        }
        if len(directions) > 1:
            return CONFLICTING_TIPS
        parts = [forecast.group().strip()]
        flat = _FLAT.search(domestic)
        if flat and flat.group() not in parts[0]:
            parts.append(flat.group())
    else:
        parts = _SETTLEMENT.findall(text)
        if not parts:
            # An isolated international-market sentence is not a domestic forecast.
            domestic = re.sub(r"[^。；]*?(?:国际油价|WTI|布伦特)[^。；]*", "", text)
            flat = _FLAT.search(domestic)
            parts = [flat.group()] if flat else []
    return "，".join(re.sub(r"\s+", "", part) for part in parts) + "。" if parts else NO_CONCISE_TIPS


def parse_oilprice(
    content: bytes | str, source: str = DEFAULT_SOURCE, tips_mode: str = DEFAULT_TIPS_MODE
) -> tuple[str, dict[str, str | None]]:
    """Parse one selected source into compatible attributes and original tips."""
    if source not in SOURCES or tips_mode not in TIPS_MODES:
        raise ValueError("Invalid OilPrice source or tips mode")
    if isinstance(content, bytes):
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                content = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("Cannot decode oil price page")
    soup = BeautifulSoup(content, "html.parser")
    for element in soup.select("script, style"):
        element.decompose()
    parser = _parse_qiyoujiage if source == SOURCE_QIYOUJIAGE else _parse_huangjinjiage
    state, prices, tips = parser(soup)
    if not any(value is not None for value in prices.values()):
        raise ValueError("No valid fuel prices found on oil price page")
    return state, {**prices, "tips": tips if tips_mode == "full" else concise_tips(tips), "tips_full": tips}
