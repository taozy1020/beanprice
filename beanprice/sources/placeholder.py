"""生成虚假的价格实现用于自己填。"""

from __future__ import annotations

import datetime
from decimal import Decimal

from beanprice import source


class PlaceHolderError(ValueError):
    """占位符 source 错误。"""


CURRENCY = "CNY"
TIMEZONE = datetime.timezone(datetime.timedelta(hours=+8), "Asia/Shanghai")


def get_price_series(
    ticker: str, time_begin: datetime.datetime, time_end: datetime.datetime
) -> list[tuple[Decimal, datetime.datetime]]:
    """获取价格序列。"""
    return [(Decimal("NaN"), time_end)]


class Source(source.Source):
    def get_latest_price(self, ticker):
        end_time = datetime.datetime.now(TIMEZONE)
        begin_time = end_time - datetime.timedelta(days=10)
        prices = get_price_series(ticker, begin_time, end_time)
        last_price = prices[0]
        return source.SourcePrice(last_price[0], last_price[1], CURRENCY)

    def get_historical_price(self, ticker, time):
        prices = get_price_series(ticker, time - datetime.timedelta(days=10), time)
        last_price = prices[0]
        return source.SourcePrice(last_price[0], last_price[1], CURRENCY)

    def get_prices_series(self, ticker, time_begin, time_end):
        res = [source.SourcePrice(x[0], x[1], CURRENCY) for x in get_price_series(ticker, time_begin, time_end)]
        return sorted(res, key=lambda x: x.time)
