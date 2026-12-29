"""On vérifie les frais, le filtre et les comparaisons entre stratégies."""

import numpy as np
import pandas as pd
import pytest

from crypto_backtest import ConfigError, DataError, run_backtest
from crypto_backtest.engine import trade_cost
from crypto_backtest.sample import scenario
from crypto_backtest.study import COMBINATIONS, PERIODS, annual_contributions, period_returns
from crypto_backtest.config import ROOT


def test_self_financing():
    # On vend A pour 100 USDT. On peut réinvestir dans B ce qui reste après les deux commissions.
    old, new = np.array([100., 0.]), np.array([0., 1.])
    traded, fees = trade_cost(old, new, 100, 10)
    assert fees == pytest.approx(.2 / 1.001)
    assert traded == pytest.approx(200 - fees)
    assert trade_cost(old, old / 100, 100, 10) == (0, 0)
    assert trade_cost(old, np.zeros(2), 100, 10) == pytest.approx((100, .1))


def test_filter_delay_cash_and_reentry(tmp_path):
    pd.DataFrame({"coin_id": ["alpha"], "symbol": ["A"]}).to_csv(tmp_path / "universe.csv", index=False)
    prices = pd.DataFrame({"date": pd.date_range("2020-01-01", periods=6),
                           "BTC": [1, 2, 1, 2, 3, 5], "A": [90, 100, 100, 110, 220, 220]})
    prices.to_csv(tmp_path / "prices.csv", index=False)
    params = dict(start="2020-01-03", end="2020-01-06", universe=["alpha"], n=1,
                  signal="momentum", weighting="equal", frequency="daily", min_history=2,
                  window=1, exposure="btc_trend", trend_days=2, folder=tmp_path, fee_bps=10)
    result = run_backtest(params)
    assert result.weights.USDT.to_list() == [0, 1, 0, 0]
    assert "BTC" not in result.weights  # On utilise le BTC comme filtre sans en détenir.
    assert result.track.value.to_list() == pytest.approx([100, 109.89, 109.89 / 1.001, 109.89 / 1.001])
    assert result.contributions.sum().sum() == pytest.approx(result.metrics["total_return"])
    with pytest.raises(DataError, match="clôtures BTC"):
        run_backtest(params | {"trend_days": 4})


def test_annual_and_monthly_boundaries():
    values = pd.Series([100., 110., 121., 99.], index=pd.date_range("2024-12-30", periods=4))
    assert period_returns(values, "Y").to_list() == pytest.approx([.1, -.1])
    monthly = period_returns(pd.DataFrame({"A": values, "B": values * 2}), "M")
    assert monthly.B.to_list() == pytest.approx([.1, -.1])


def test_growth_of_universe():
    result = run_backtest(scenario("panier"))
    assert (result.targets.iloc[0] > 0).sum() == 11
    assert (result.targets.iloc[-1] > 0).sum() == 18
    assert result.targets.PENDLE.loc[:"2023-08-01"].sum() == 0
    assert result.targets.PENDLE.at["2023-09-01"] == pytest.approx(1 / 18)
    assert len(result.track) == 2546


def test_same_selection_and_effective_size():
    free, capped, equal = [run_backtest(scenario(k)) for k in ("marche_libre", "marche", "marche_egal")]
    for result in (free, capped, equal):
        assert (result.targets > 0).equals(free.targets > 0)
    # On plafonne les poids le jour des ordres. Ensuite, les prix font varier les poids.
    assert capped.targets.max().max() == pytest.approx(.30)
    assert capped.weights.max().max() > .30
    indexes = pd.read_csv(ROOT / "resultats" / "comparaison.csv", index_col=0)
    assert indexes.at["marche_egal", "effective_n"] == pytest.approx(8)
    assert indexes.at["marche", "effective_n"] > indexes.at["marche_libre", "effective_n"]


def test_same_conditions_in_each_comparison():
    table = pd.read_csv(ROOT / "resultats" / "croisement.csv")
    assert len(table) == 4 * len(PERIODS)
    for period, (start, end) in PERIODS.items():
        subset = table[table.period == period]
        assert set(subset.scenario) == set(COMBINATIONS)
        assert (subset.start == start).all() and (subset.end == end).all()
        assert len(subset[["signal", "weighting"]].drop_duplicates()) == 4
    base = scenario("mom_long")
    for key in COMBINATIONS:
        params = scenario(key)
        assert params == base | {"signal": params["signal"], "weighting": params["weighting"]}
        result = run_backtest(params)
        row = table[(table.scenario == key) & (table.period == "total")].iloc[0]
        assert row.sharpe == pytest.approx(result.metrics["sharpe"])


def test_removing_an_asset_means_reranking():
    table = pd.read_csv(ROOT / "resultats" / "exclusions.csv", index_col=0)
    params = scenario("vol_filtre")
    assert set(table.coin_id) == set(params["universe"])
    base = run_backtest(params)
    params["universe"].remove("bitcoin")
    other = run_backtest(params)
    assert base.weights.USDT.equals(other.weights.USDT)
    assert "BTC" not in other.weights
    assert table.at["BTC", "delta_annual"] == pytest.approx(
        other.metrics["annual_return"] - base.metrics["annual_return"])


@pytest.mark.parametrize("key", ["btc", "vol_long", "vol_filtre", "marche", "defi"])
def test_accounting(key):
    result = run_backtest(scenario(key))
    track = result.track
    assert np.allclose(result.weights.sum(axis=1), 1)
    assert np.allclose(result.orders.abs().sum(axis=1), track.traded.loc[result.orders.index])
    assert np.allclose(result.weights.loc[result.targets.index], result.targets)
    assert np.allclose(result.contributions.sum(axis=1).cumsum(), track.base_100 / 100 - 1)
    assert (1 + period_returns(track.value, "Y")).prod() == pytest.approx(1 + result.metrics["total_return"])
    assert track.fees.sum() == pytest.approx(track.traded.sum() * scenario(key)["fee_bps"] / 10000)


@pytest.mark.parametrize("change", [{"fee_bps": -1}, {"fee_bps": 101}, {"trend_days": 1}, {"n": "?"}])
def test_bad_parameters(change):
    with pytest.raises(ConfigError):
        run_backtest(scenario("vol_long") | change)


def test_annual_attribution():
    folder = ROOT / "resultats"
    years = pd.read_csv(folder / "annees.csv", index_col=0)
    gains = pd.read_csv(folder / "contributions_annuelles.csv", index_col=0)
    assert gains.index.equals(years.index)
    assert np.allclose(gains.sum(axis=1), years.vol_filtre)
    assert gains.loc[2021].idxmax() == "BNB"
    result = run_backtest(scenario("vol_filtre") | {"initial": 730})
    annual, starts = annual_contributions(result)
    assert starts.loc[2020] == 730
    assert starts.loc[2021] == pytest.approx(result.track.value.loc["2020-12-31"])
    assert np.allclose(gains, annual)


def test_same_exposure_for_all_filtered_strategies():
    btc = run_backtest(scenario("btc_filtre"))
    for key in ["panier_filtre", "vol_filtre", "mom_filtre"]:
        result = run_backtest(scenario(key))
        assert result.weights.USDT.equals(btc.weights.USDT)
