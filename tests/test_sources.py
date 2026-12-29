"""On reproduit les formats des deux API, sans dépendre d'Internet."""

import pandas as pd
import pytest
from requests import Timeout

from crypto_backtest import DataError, run_backtest
from crypto_backtest.collect import Collector
from crypto_backtest.sample import GROUPS

DATES = pd.date_range("2026-01-01", periods=12)
TIMES = [date.value // 10**6 for date in DATES]


class FakeGecko:
    def get_coins_categories_list(self):
        return [{"category_id": "test", "name": "Test"}]

    def get_coins_markets(self, vs_currency, category, per_page, page):
        # On remplit la première page pour obliger le collecteur à aller chercher beta sur la suivante.
        if page == 1:
            return [{"id": "alpha", "market_cap": 1}] * 250
        return [{"id": "beta", "market_cap": 5000}]

    def get_exchanges_tickers_by_id(self, id, coin_ids, page):
        if page == 1:
            return {"tickers": [{"coin_id": "alpha", "base": "A", "target": "USDT"}] * 100}
        return {"tickers": [{"coin_id": "beta", "base": "ZZ", "target": "EUR"},
                            {"coin_id": "beta", "base": "B", "target": "USDT"}]}

    def get_coin_market_chart_by_id(self, id, vs_currency, days):
        cap = 80 if id == "alpha" else 20
        return {"market_caps": [[t, cap] for t in TIMES] + [[TIMES[8] + 8000, 9999]]}


class FakeBinance:
    def get_historical_klines(self, symbol, interval, start_str, end_str):
        assert interval == "1d"
        return [[t, 0, 0, 0, 100 + i if symbol == "AUSDT" else 100]
                for i, t in enumerate(TIMES) if start_str <= t <= end_str]


def test_api_csv_equivalence_and_pagination(tmp_path, monkeypatch):
    monkeypatch.setattr("crypto_backtest.collect.utc_now", lambda: pd.Timestamp("2026-02-01", tz="UTC"))
    collector = Collector(FakeGecko(), FakeBinance(), interval=0)
    monkeypatch.setattr("crypto_backtest.collect.Collector", lambda: collector)
    monkeypatch.setitem(GROUPS, "test", ["alpha", "beta"])
    config = dict(folder=tmp_path, universe="test", n=2, start="2026-01-04",
                  end="2026-01-10", min_history=2)
    api = run_backtest(config | {"source": "api"})
    csv = run_backtest(config)
    assert list(api.targets.iloc[0]) == pytest.approx([0.8, 0.2])
    # On doit retrouver dix points à minuit, sans la valeur de 9 999 ajoutée en cours de journée.
    assert len(pd.read_csv(tmp_path / "caps.csv")) == 10
    for key, table in api.tables().items():
        assert table.equals(csv.tables()[key])


def test_failure_after_three_attempts(monkeypatch):
    class BrokenGecko:
        calls = 0

        def get_coins_categories_list(self):
            self.calls += 1
            raise Timeout("Service indisponible")

    fake = BrokenGecko()
    monkeypatch.setattr("crypto_backtest.collect.time.sleep", lambda seconds: None)
    with pytest.raises(DataError, match="Service indisponible"):
        Collector(fake, FakeBinance(), interval=0).universe({"test": ["alpha"]})
    assert fake.calls == 3


def test_before_cap_history(tmp_path):
    with pytest.raises(DataError, match="365"):
        run_backtest(dict(start="2018-01-10", end="2018-01-20", source="api",
                          universe=["bitcoin"], n=1, folder=tmp_path))


def test_ambiguous_symbol():
    class AmbiguousGecko:
        def get_exchanges_tickers_by_id(self, id, coin_ids, page):
            return {"tickers": [{"coin_id": coin, "base": "A", "target": "USDT"}
                                for coin in coin_ids]}

    with pytest.raises(DataError, match="plusieurs identifiants"):
        Collector(AmbiguousGecko(), FakeBinance(), interval=0).pairs(["alpha", "beta"])


class LateBinance(FakeBinance):
    def get_historical_klines(self, symbol, interval, start_str, end_str):
        rows = super().get_historical_klines(symbol, interval, start_str, end_str)
        return rows if symbol == "AUSDT" else [row for row in rows if row[0] >= TIMES[8]]

    def get_klines(self, symbol, interval, startTime, limit):
        assert symbol == "BUSDT" and startTime == 0 and limit == 1
        return [[TIMES[8]]]


@pytest.mark.parametrize("end", ["2026-01-07", "2026-01-12"])
def test_listing_before_or_after_end(tmp_path, monkeypatch, end):
    collector = Collector(FakeGecko(), LateBinance(), interval=0)
    monkeypatch.setattr("crypto_backtest.collect.Collector", lambda: collector)
    params = dict(folder=tmp_path, universe=["alpha", "beta"], n=1, start="2026-01-04",
                  end=end, signal="momentum", weighting="equal", frequency="daily",
                  min_history=2, window=1)
    api = run_backtest(params | {"source": "api"})
    csv = run_backtest(params)
    for name, table in api.tables().items():
        assert table.equals(csv.tables()[name])
    # B commence à coter le 9. On attend deux clôtures avant de le classer le 11.
    assert api.scores.B.loc[:"2026-01-10"].isna().all()
    if end == "2026-01-12":
        assert api.scores.B.at["2026-01-11"] == 0
    for source in ("csv", "api"):
        with pytest.raises(DataError, match="insuffisant"):
            run_backtest(params | dict(n=2, source=source))


@pytest.mark.parametrize("first", [[], [[TIMES[0]]]])
def test_api_empty_reply_is_not_enough_to_infer_listing(first):
    class Missing(LateBinance):
        def get_klines(self, **params):
            return first

    with pytest.raises(DataError, match="BUSDT"):
        Collector(FakeGecko(), Missing(), 0).prices("BUSDT", DATES[1], DATES[6])


def test_truncated_first_price_is_detected(tmp_path, monkeypatch):
    collector = Collector(FakeGecko(), LateBinance(), interval=0)
    monkeypatch.setattr("crypto_backtest.collect.Collector", lambda: collector)
    params = dict(folder=tmp_path, universe=["alpha", "beta"], start="2026-01-04", end="2026-01-12",
                  n=1, signal="momentum", weighting="equal", min_history=2, window=1)
    run_backtest(params | {"source": "api"})
    prices = pd.read_csv(tmp_path / "prices.csv")
    prices.loc[prices.date == "2026-01-09", "B"] = None
    prices.to_csv(tmp_path / "prices.csv", index=False)
    with pytest.raises(DataError, match="2026-01-09"):
        run_backtest(params)
