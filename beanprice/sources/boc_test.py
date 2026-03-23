"""Tests for Bank of China source."""

import datetime
import unittest
from decimal import Decimal
from unittest import mock

from dateutil import tz

from beanprice import source
from beanprice.sources import boc


# ruff: noqa: E501

# 模拟中行外汇牌价页面的 HTML 响应
MOCK_BOC_HTML = """
<!DOCTYPE html>
<html>
<body>
<table>
<tr>
<td>美元</td><td>710.50</td><td>705.50</td><td>713.25</td>
</tr>
<tr>
<td>港币</td><td>90.85</td><td>90.25</td><td>91.12</td>
</tr>
<tr>
<td>欧元</td><td>775.25</td><td>770.15</td><td>778.50</td>
</tr>
</table>
</body>
</html>
"""

# 空响应（没有匹配的货币）
EMPTY_BOC_HTML = """
<!DOCTYPE html>
<html>
<body>
<table>
</table>
</body>
</html>
"""


class MockResponse:
    """模拟 urllib.request.urlopen 返回的响应对象。"""

    def __init__(self, content: str, status_code: int = 200):
        self.content = content.encode("utf-8")
        self.status_code = status_code

    def read(self):
        return self.content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def mock_urlopen(content: str, status_code: int = 200):
    """返回用于 patch urlopen 的 context manager。"""
    response = MockResponse(content, status_code)
    # 需要 patch boc 模块内的 urlopen，而不是 urllib.request.urlopen
    return mock.patch("beanprice.sources.boc.urlopen", return_value=response)


class BocPriceFetcher(unittest.TestCase):
    """测试中国银行汇率获取功能。"""

    def test_fetch_boc_exchange_rate_success(self):
        """测试成功获取汇率。"""
        with mock_urlopen(MOCK_BOC_HTML):
            rate = boc.fetch_boc_exchange_rate("美元")
            self.assertIsNotNone(rate)
            self.assertEqual(Decimal("7.1050"), rate)

    def test_fetch_boc_exchange_rate_multiple_currencies(self):
        """测试获取多种货币汇率。"""
        with mock_urlopen(MOCK_BOC_HTML):
            usd_rate = boc.fetch_boc_exchange_rate("美元")
            hkd_rate = boc.fetch_boc_exchange_rate("港币")
            eur_rate = boc.fetch_boc_exchange_rate("欧元")

            self.assertEqual(Decimal("7.1050"), usd_rate)
            self.assertEqual(Decimal("0.9085"), hkd_rate)
            self.assertEqual(Decimal("7.7525"), eur_rate)

    def test_fetch_boc_exchange_rate_not_found(self):
        """测试货币名称在响应中不存在时返回 None。"""
        with mock_urlopen(EMPTY_BOC_HTML):
            rate = boc.fetch_boc_exchange_rate("美元")
            self.assertIsNone(rate)

    def test_fetch_boc_exchange_rate_past_date(self):
        """测试请求历史日期时返回 None。"""
        past_date = datetime.date(2020, 1, 1)
        with mock_urlopen(MOCK_BOC_HTML):
            rate = boc.fetch_boc_exchange_rate("美元", past_date)
            self.assertIsNone(rate)

    def test_fetch_boc_exchange_rate_today(self):
        """测试请求今天日期时正常返回。"""
        today = datetime.date.today()
        with mock_urlopen(MOCK_BOC_HTML):
            rate = boc.fetch_boc_exchange_rate("美元", today)
            self.assertIsNotNone(rate)
            self.assertEqual(Decimal("7.1050"), rate)

    def test_fetch_boc_exchange_rate_network_error(self):
        """测试网络错误时抛出 BocError。"""
        with mock.patch(
            "beanprice.sources.boc.urlopen", side_effect=Exception("Network error")
        ):
            with self.assertRaises(boc.BocError) as context:
                boc.fetch_boc_exchange_rate("美元")
            self.assertIn("获取中行汇率失败", str(context.exception))

    def test_parse_boc_name_standard_code(self):
        """测试标准货币代码转换。"""
        src = boc.Source()
        self.assertEqual("美元", src._parse_boc_name("USD"))
        self.assertEqual("港币", src._parse_boc_name("HKD"))
        self.assertEqual("欧元", src._parse_boc_name("EUR"))

    def test_parse_boc_name_chinese_name(self):
        """测试直接使用中文货币名称。"""
        src = boc.Source()
        self.assertEqual("美元", src._parse_boc_name("美元"))
        self.assertEqual("港币", src._parse_boc_name("港币"))

    def test_parse_boc_name_invalid_ticker(self):
        """测试无效的 ticker 抛出 BocError。"""
        src = boc.Source()
        with self.assertRaises(boc.BocError) as context:
            src._parse_boc_name("INVALID")
        self.assertIn("不支持的货币代码", str(context.exception))
        self.assertIn("INVALID", str(context.exception))

    def test_get_latest_price_success(self):
        """测试获取最新价格。"""
        with mock_urlopen(MOCK_BOC_HTML):
            src = boc.Source()
            price = src.get_latest_price("USD")
            self.assertIsInstance(price, source.SourcePrice)
            self.assertEqual(Decimal("7.1050"), price.price)
            self.assertEqual("CNY", price.quote_currency)
            self.assertIsNotNone(price.time)

    def test_get_latest_price_not_found(self):
        """测试货币不存在时返回 None。"""
        with mock_urlopen(EMPTY_BOC_HTML):
            src = boc.Source()
            price = src.get_latest_price("USD")
            self.assertIsNone(price)

    def test_get_latest_price_invalid_ticker(self):
        """测试无效 ticker 抛出异常。"""
        src = boc.Source()
        with self.assertRaises(boc.BocError):
            src.get_latest_price("XYZ")

    def test_get_historical_price_today(self):
        """测试获取今天的历史价格。"""
        with mock_urlopen(MOCK_BOC_HTML):
            src = boc.Source()
            # 使用当前日期的 UTC 时间
            today = datetime.datetime.combine(
                datetime.date.today(), datetime.time(12, 0, 0), tzinfo=tz.tzutc()
            )
            price = src.get_historical_price("USD", today)
            self.assertIsInstance(price, source.SourcePrice)
            self.assertEqual(Decimal("7.1050"), price.price)
            self.assertEqual("CNY", price.quote_currency)
            # 验证时间是今天的 16:00 UTC
            self.assertEqual(datetime.date.today(), price.time.date())

    def test_get_historical_price_past_date(self):
        """测试获取过去日期的历史价格返回 None。"""
        with mock_urlopen(MOCK_BOC_HTML):
            src = boc.Source()
            past_time = datetime.datetime(2020, 1, 1, 0, 0, 0, tzinfo=tz.tzutc())
            price = src.get_historical_price("USD", past_time)
            self.assertIsNone(price)

    def test_get_prices_series_not_supported(self):
        """测试价格序列查询返回 None（不支持）。"""
        src = boc.Source()
        time_begin = datetime.datetime(2020, 1, 1, 0, 0, 0, tzinfo=tz.tzutc())
        time_end = datetime.datetime(2020, 1, 31, 0, 0, 0, tzinfo=tz.tzutc())
        result = src.get_prices_series("USD", time_begin, time_end)  # pylint: disable=assignment-from-none
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
