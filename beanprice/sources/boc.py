"""从中国银行获取外汇牌价的 beanprice source 实现。

支持的货币代码格式：
- 标准货币代码：USD, HKD, EUR 等（见 BOC_EXCHANGE_NAMES）
- 中行货币名称：美元, 港币, 欧元 等

注意：中国银行仅提供当日最新汇率，不支持历史数据查询。
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Optional
from urllib.request import Request, urlopen

from beanprice import source

_BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"


class BocError(ValueError):
    """中国银行 API 返回的错误。"""


def fetch_boc_exchange_rate(boc_name: str, target_date: Optional[date] = None) -> Optional[Decimal]:
    """从中国银行获取外币对人民币的汇率。

    Args:
        boc_name: 中行货币名称（如"美元"、"港币"）
        target_date: 目标日期。仅当日期为今天或 None 时能获取数据。

    Returns:
        外币现汇买入价（单位：1 外币 = X 人民币），失败返回 None

    Raises:
        BocError: 网络请求失败或响应格式错误时抛出
    """
    try:
        is_today = target_date is None or target_date == date.today()

        # 仅支持获取当日汇率
        if not is_today:
            return None

        # 匹配中行网页表格：货币名称 | 现汇买入价 | 现钞买入价 | ...
        pattern = (
            rf"<td[^>]*>{boc_name}</td>\s*<td[^>]*>([^<]+)</td>\s*" rf"<td[^>]*>([^<]+)</td>\s*<td[^>]*>([^<]+)</td>"
        )

        url = "https://www.boc.cn/sourcedb/whpj/"
        req = Request(url)
        req.add_header("User-Agent", _BROWSER_UA)
        req.add_header("Referer", "https://www.boc.cn")

        with urlopen(req, timeout=15) as response:
            content = response.read().decode("utf-8", errors="ignore")

        match = re.search(pattern, content)
        if match:
            buy_rate_str = match.group(1).strip()
            if buy_rate_str:
                # 中行汇率单位是"100外币=X人民币"，需要除以100
                return Decimal(buy_rate_str) / 100

        return None
    except Exception as exc:
        raise BocError(f"获取中行汇率失败 ({boc_name}): {exc}") from exc


# 中行支持的货币代码到中文名称的映射
BOC_EXCHANGE_NAMES: dict[str, str] = {
    "USD": "美元",
    "HKD": "港币",
    "EUR": "欧元",
    "JPY": "日元",
    "GBP": "英镑",
    "THB": "泰国铢",
    "MOP": "澳门元",
    "SGD": "新加坡元",
}


class Source(source.Source):
    """中国银行外汇牌价 source。

    支持的 ticker 格式：
    - 标准货币代码：USD, HKD, EUR, JPY, GBP 等
    - 中行货币名称：美元, 港币, 欧元 等

    注意：仅支持获取当日最新汇率，无法获取历史数据。
    """

    def _to_source_price(self, price: Decimal, price_date: Optional[date]) -> source.SourcePrice:
        """将价格和日期转换为 SourcePrice 对象。

        Args:
            price: 汇率价格
            price_date: 价格日期，None 表示当前时间

        Returns:
            SourcePrice 对象，报价货币为 CNY
        """
        if price_date is None:
            when = datetime.now(UTC)
        else:
            # 使用下午 4 点作为每日报价时间（北京时间营业结束时间）
            when = datetime(price_date.year, price_date.month, price_date.day, 16, 0, tzinfo=UTC)
        return source.SourcePrice(price=price, time=when, quote_currency="CNY")

    def _parse_boc_name(self, ticker: str) -> str:
        """将 ticker 转换为中行货币名称。

        Args:
            ticker: 货币代码（如 USD）或中行货币名称（如"美元"）

        Returns:
            中行货币名称

        Raises:
            BocError: ticker 不在支持列表中时抛出
        """
        if ticker in BOC_EXCHANGE_NAMES:
            return BOC_EXCHANGE_NAMES[ticker]
        # 如果已经是中文名称，直接返回
        if ticker in BOC_EXCHANGE_NAMES.values():
            return ticker
        raise BocError(f"不支持的货币代码: {ticker}。" f"支持的代码: {', '.join(BOC_EXCHANGE_NAMES.keys())}")

    def get_latest_price(self, ticker: str) -> Optional[source.SourcePrice]:
        """获取最新汇率。

        Args:
            ticker: 货币代码或中行货币名称

        Returns:
            SourcePrice 对象，失败返回 None
        """
        boc_name = self._parse_boc_name(ticker)
        price = fetch_boc_exchange_rate(boc_name, None)
        if price is None:
            return None
        return self._to_source_price(price, None)

    def get_historical_price(self, ticker: str, time: datetime) -> Optional[source.SourcePrice]:
        """获取历史汇率。

        注意：中行仅提供当日汇率，因此仅当 time 为今天时才能返回数据。

        Args:
            ticker: 货币代码或中行货币名称
            time: 目标日期时间

        Returns:
            SourcePrice 对象，日期不是今天或失败时返回 None
        """
        boc_name = self._parse_boc_name(ticker)
        target_date = time.date()
        price = fetch_boc_exchange_rate(boc_name, target_date)
        if price is None:
            return None
        return self._to_source_price(price, target_date)

    def get_prices_series(
        self, ticker: str, time_begin: datetime, time_end: datetime
    ) -> Optional[list[source.SourcePrice]]:
        """获取价格序列。

        注意：中行不支持历史数据查询，始终返回 None。

        Args:
            ticker: 货币代码或中行货币名称
            time_begin: 起始时间
            time_end: 结束时间

        Returns:
            None（不支持）
        """
        return None
