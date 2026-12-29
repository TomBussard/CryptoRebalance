"""On vérifie que les règles d'exposition ne lisent jamais l'avenir et s'appliquent à tout panier."""

import numpy as np
import pandas as pd
import pytest

from app import RULES, app
from crypto_backtest import ConfigError, DataError, run_backtest
from crypto_backtest.config import ROOT
from crypto_backtest.exposure import EXPOSURES, Exposure
from crypto_backtest.engine import performance
from crypto_backtest.sample import EXPOSED, scenario
from crypto_backtest.study import BASKETS, RULE_PERIODS, constant_share, timing

PRICES = pd.read_csv(ROOT / "donnees" / "prices.csv", index_col="date", parse_dates=True)
MVRV = pd.read_csv(ROOT / "donnees" / "mvrv.csv", index_col="date", parse_dates=True).mvrv


def held_share(name):
    """On indexe les parts par jour détenu, plus simple à relire que le jour de l'ordre."""
    shares = EXPOSURES[name](200).shares(PRICES.BTC, MVRV)
    return shares.set_axis(shares.index.shift(1, freq="D")).loc["2020-01-02":]


@pytest.fixture
def half():
    class Half(Exposure):
        def decide(self, held, known, mvrv):
            return pd.Series(.5, index=known.index)

    EXPOSURES["moitie"] = Half
    yield "moitie"
    del EXPOSURES["moitie"]


@pytest.mark.parametrize("key", EXPOSED)
def test_accounting(key):
    result = run_backtest(scenario(key))
    assert (result.weights >= 0).all().all() and (result.targets >= 0).all().all()
    assert np.allclose(result.weights.sum(axis=1), 1)
    assert np.allclose(result.orders.abs().sum(axis=1), result.track.traded.loc[result.orders.index])
    assert np.allclose(result.contributions.sum(axis=1).cumsum(), result.track.base_100 / 100 - 1)
    assert result.track.fees.sum() == pytest.approx(result.track.traded.sum() / 1000)


@pytest.mark.parametrize("name", EXPOSURES)
def test_no_future_data(name):
    # On change les cours et le MVRV à partir du jour J. Les décisions jusqu'à J ne bougent pas.
    day = pd.Timestamp("2023-05-17")
    btc, mvrv = PRICES.BTC.copy(), MVRV.copy()
    noise = np.random.default_rng(1)
    btc.loc[day:] *= noise.uniform(.2, 5, len(btc.loc[day:]))
    mvrv.loc[day:] *= noise.uniform(.2, 5, len(mvrv.loc[day:]))
    rule = EXPOSURES[name](200)
    normal, changed = rule.shares(PRICES.BTC, MVRV), rule.shares(btc, mvrv)
    pd.testing.assert_series_equal(normal.loc["2020":day], changed.loc["2020":day])
    assert not normal.loc[day:].equals(changed.loc[day:])


@pytest.mark.parametrize("name", EXPOSURES)
def test_rule_keeps_selection_and_relative_weights(name):
    # La règle change la part investie, jamais les actifs choisis ni leurs proportions.
    base = scenario("vol_long")
    free, ruled = run_backtest(base), run_backtest(base | {"exposure": name})
    days = free.targets.index
    crypto = ruled.targets.loc[days].drop(columns="USDT")
    share = 1 - ruled.targets.USDT.loc[days]
    assert np.allclose(crypto, free.targets[crypto.columns].mul(share, axis=0))
    assert np.allclose(share, EXPOSURES[name](200).shares(PRICES.BTC, MVRV).loc[days])


def test_calendar_days():
    week = held_share("weekday")
    assert set(week.index[week > 0].weekday) == {0, 1, 2, 4, 5}
    month = held_share("turn_of_month")
    assert set(month.index[month > 0].day) <= {1, 2, 3, 4, 5, 6, *range(25, 32)}
    assert (held_share("month_of_year").loc["2024-05"] == 0).all()


def test_order_the_day_before():
    # Pour éviter la variation du dimanche, on vend à la clôture du samedi.
    result = run_backtest(scenario("btc") | dict(exposure="weekday", start="2024-01-01"))
    assert result.weights.USDT.loc["2024-01-06"] == 1
    assert result.track.value.loc["2024-01-07"] <= result.track.value.loc["2024-01-06"]
    monday = result.weights.BTC.loc["2024-01-07"]
    move = PRICES.BTC.loc["2024-01-08"] / PRICES.BTC.loc["2024-01-07"] - 1
    gain = result.contributions.BTC.loc["2024-01-08"] * 100 / result.track.value.loc["2024-01-07"]
    assert monday > 0 and gain == pytest.approx(monday * move)


def test_orders_only_when_share_changes(half):
    # Avec une part constante, il ne reste que les sélections mensuelles.
    result = run_backtest(scenario("vol_long") | {"exposure": half, "start": "2024-01-15", "end": "2024-04-10"})
    assert list(result.targets.index.strftime("%m-%d")) == ["01-15", "02-01", "03-01", "04-01"]
    trend = run_backtest(scenario("vol_filtre"))
    assert len(trend.targets) == 84


def test_timing_ignores_constant_share(half):
    config = scenario("vol_long") | dict(frequency="daily", fee_bps=0, start="2024-01-01")
    always, result = run_backtest(config), run_backtest(config | {"exposure": half})
    fixed = constant_share(config, always, .5, result.targets.index)
    assert np.allclose(result.track.value, fixed.value)
    stats = timing(result.track, fixed)
    assert stats["timing_annual"] == pytest.approx(0, abs=1e-10)
    assert np.isnan(stats["timing_t"])


def test_constant_share_matches_engine(half):
    config = scenario("vol_long") | {"start": "2022-01-01"}
    expected = run_backtest(config | {"exposure": half}).metrics
    always = run_backtest(config)
    fixed = constant_share(config, always, .5, always.targets.index)
    assert performance(fixed.value) == pytest.approx(expected)


def test_rejected_settings(tmp_path):
    with pytest.raises(ConfigError, match="inconnue"):
        run_backtest(scenario("btc") | {"exposure": "lune"})
    with pytest.raises(DataError, match="362 clôtures BTC"):
        run_backtest(scenario("btc") | {"exposure": "month_of_year", "start": "2018-01-01"})
    for name in ("prices", "universe"):
        (tmp_path / f"{name}.csv").write_bytes((ROOT / "donnees" / f"{name}.csv").read_bytes())
    with pytest.raises(DataError, match="MVRV"):
        run_backtest(scenario("vol_mvrv") | {"folder": tmp_path})
    MVRV.drop(pd.Timestamp("2022-03-04")).to_csv(tmp_path / "mvrv.csv")
    with pytest.raises(DataError, match="chaque jour"):
        run_backtest(scenario("vol_mvrv") | {"folder": tmp_path})


def test_study_table():
    table = pd.read_csv(ROOT / "resultats" / "exposition.csv")
    assert len(table) == len(RULE_PERIODS) * len(BASKETS) * (len(EXPOSURES) + 1)
    # Les lignes communes avec l'étude du filtre doivent donner le même résultat.
    long = pd.read_csv(ROOT / "resultats" / "long_terme.csv", index_col=0)
    total = table[table.period == "total"].set_index(["basket", "exposure_rule"])
    for basket, filtered in zip(BASKETS, ("btc_filtre", "panier_filtre", "mom_filtre", "vol_filtre")):
        assert total.sharpe[basket, "none"] == pytest.approx(long.sharpe[basket])
        assert total.sharpe[basket, "btc_trend"] == pytest.approx(long.sharpe[filtered])
    start, end = RULE_PERIODS["apres"]
    row = table[(table.period == "apres") & (table.basket == "vol_long") & (table.exposure_rule == "mvrv_trend")].iloc[0]
    result = run_backtest(scenario("vol_mvrv") | {"start": start, "end": end})
    assert row.sharpe == pytest.approx(result.metrics["sharpe"])


def test_pages():
    assert set(RULES) == {"", *EXPOSURES}
    client = app.test_client()
    page = client.get("/comparaison").text
    assert 'id="exposition"' in page and "/?preset=vol_long&amp;exposure=mvrv_trend&amp;ref=vol_long" in page
    for key in EXPOSED:
        response = client.get("/?preset=" + key)
        assert response.status_code == 200
        assert f"<h1>{EXPOSED[key][0].replace(chr(39), '&#39;')}</h1>" in response.text
    assert client.get("/?preset=btc&exposure=mvrv_trend&ref=btc").status_code == 200
    assert client.get("/?preset=btc&exposure=lune").status_code == 400
