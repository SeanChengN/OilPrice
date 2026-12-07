"""Parse fuel prices without depending on Home Assistant.

Vertical table support follows cheny95/oilprice-for-homeassistant, commit
d8d591cf06f663e3e2e88f27548c621e9e85dc06 (GPL-3.0).
"""

import re

from bs4 import BeautifulSoup

BASE_URL = "https://www.huangjinjiage.cn/oil/{region}.html"
FUEL_KEYS = ("92", "95", "98", "0")
_PLACEHOLDERS = ("", "-", "—", "--")
_LATEST_NEWS = re.compile(r"今日油价(?:涨跌)?最新消息[:：]")
_NEWS = re.compile(r"油价调整最新消息[:：]")
_ADJUSTMENT = re.compile(
    r"(?:下次国内成品油价调整窗口时间为|油价下次调价时间[为:：]?|下次油价)"
    r"\s*(?:\d{4}年)?\d{1,2}月\d{1,2}日"
    r"(?:\s*\d{1,2}(?:[:：]\d{2}|[时点]))?(?:调整)?"
)


def region_url(region: str) -> str:
    """Translate legacy region aliases without changing saved configuration."""
    return BASE_URL.format(region=canonical_region(region))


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


def parse_oilprice(content: bytes | str) -> tuple[str, dict[str, str | None]]:
    """Return the existing sensor's adjustment state and fuel/tips attributes."""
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
    return state, {**prices, "tips": tips}
