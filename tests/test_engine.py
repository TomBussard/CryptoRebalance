"""On utilise deux actifs fictifs pour pouvoir refaire les calculs à la main."""

from math import sqrt

import numpy as np
import pandas as pd
import pytest

from crypto_backtest import ConfigError, ConstraintError, DataError, run_backtest
from crypto_backtest.engine import performance
from crypto_backtest.sample import scenario
from crypto_backtest.strategies import MaxWeight, MomentumSignal


@pytest.fixture
def config(tmp_path):
    dates = pd.date_range("2026-01-01", periods=12, name="date")
    pd.DataFrame({"coin_id": ["alpha", "beta"], "symbol": ["A", "B"],
                  "theme": ["test", "test"]}).to_csv(tmp_path / "universe.csv", index=False)
    prices = pd.DataFrame({"A": [100] * 4 + [110] * 8, "B": [100] * 12}, index=dates)
    caps = pd.DataFrame({"A": [70] * 3 + [20] * 9, "B": [30] * 3 + [80] * 9}, index=dates)
    prices.to_csv(tmp_path / "prices.csv")
    caps.to_csv(tmp_path / "caps.csv")
    return dict(folder=tmp_path, universe="test", start="2026-01-04", end="2026-01-12",
                n=2, min_history=2, window=1, weighting="equal", frequency="weekly")


def test_drift_and_export(config, tmp_path):
    result = run_backtest(config | {"initial": 1000})
    # On place 500 sur chaque actif. A gagne 10 % et B reste stable, soit 50 de gain.
    assert result.track.value.iloc[1] == pytest.approx(1050)
    assert result.track.base_100.iloc[1] == pytest.approx(105)
    assert list(result.weights.iloc[1]) == pytest.approx([55 / 105, 50 / 105])
    assert list(result.weights.iloc[7]) == pytest.approx([0.5, 0.5])
    assert len(result.targets) == 2
    result.export(tmp_path)
    for name in result.tables():
        assert not pd.read_csv(tmp_path / f"{name}.csv").empty


def test_new_ranking_only_when_available(config):
    result = run_backtest(config | {"frequency": "daily", "n": 1})
    # Avec les deux jours de décalage, on ne doit voir le changement du 4 que le 6.
    assert result.targets.A.iloc[:3].tolist() == [1, 1, 0]
    assert result.track.base_100.iloc[1] == pytest.approx(110)


def test_no_same_close_gain(config):
    result = run_backtest(config | {"frequency": "daily", "n": 1, "signal": "momentum"})
    # On fait doubler B le 5. On ne doit pas profiter de la hausse si on l'achète le 6.
    prices = pd.read_csv(config["folder"] / "prices.csv")
    prices.loc[4, "B"] = 200
    prices.to_csv(config["folder"] / "prices.csv", index=False)
    other = run_backtest(config | {"frequency": "daily", "n": 1, "signal": "momentum"})
    assert other.track.value.iloc[1] == result.track.value.iloc[1]
    assert other.targets.B.iloc[1:3].tolist() == [0, 1]


def test_future_changes_do_not_rewrite_the_past(config):
    options = config | {"frequency": "daily", "weighting": "market_cap", "signal": "momentum"}
    before = run_backtest(options)
    for name in ["prices", "caps"]:
        path = config["folder"] / f"{name}.csv"
        table = pd.read_csv(path)
        table.loc[table.date > "2026-01-08", "B"] *= 100
        table.to_csv(path, index=False)
    after = run_backtest(options)
    for name in ["track", "targets", "weights", "scores"]:
        pd.testing.assert_frame_equal(getattr(before, name).loc[:"2026-01-08"],
                                      getattr(after, name).loc[:"2026-01-08"])


def test_late_listing_then_gap(config):
    path = config["folder"] / "prices.csv"
    table = pd.read_csv(path)
    table.loc[:2, "A"] = np.nan
    table.to_csv(path, index=False)
    scenario = config | {"n": 1, "frequency": "daily", "signal": "momentum"}
    assert run_backtest(scenario).targets.A.iloc[:3].tolist() == [0, 0, 1]
    table.loc[6, "A"] = np.nan
    table.to_csv(path, index=False)
    with pytest.raises(DataError, match="2026-01-07"):
        run_backtest(scenario)


def test_caps_not_needed_for_price_only(config):
    path = config["folder"] / "caps.csv"
    pd.read_csv(path).iloc[5:].to_csv(path, index=False)
    with pytest.raises(DataError, match="365"):
        run_backtest(config)
    assert run_backtest(config | {"signal": "momentum"}).track.value.iloc[-1] == 105


@pytest.mark.parametrize("raw, limit, expected", [
    ([.7, .2, .1], .5, [.5, 1/3, 1/6]),
    ([.8, .15, .05], .4, [.4, .4, .2]),
    ([.8, .15, .05], 1/3, [1/3] * 3),
])
def test_max_weight(raw, limit, expected):
    assert MaxWeight(limit).apply(pd.Series(raw)).tolist() == pytest.approx(expected)


def test_impossible_cap_and_zero_vol(config):
    with pytest.raises(ConstraintError):
        MaxWeight(0.3).apply(pd.Series([0.6, 0.3, 0.1]))
    with pytest.raises(ConstraintError, match="volatilité"):
        run_backtest(config | {"weighting": "inverse_vol", "window": 2})


def test_performance():
    values = pd.Series([100., 110., 88.])
    metrics = performance(values, risk_free=0.05)
    std = np.std([.1, -.2], ddof=1)
    daily_rate = 1.05 ** (1/365) - 1
    assert metrics["total_return"] == pytest.approx(-.12)
    assert metrics["annual_return"] == pytest.approx(.88 ** (365/2) - 1)
    assert metrics["volatility"] == pytest.approx(std * sqrt(365))
    assert metrics["sharpe"] == pytest.approx((-.05 - daily_rate) / std * sqrt(365))
    assert metrics["max_drawdown"] == pytest.approx(-.2)
    assert np.isnan(performance(pd.Series([100., 100., 100.]))["sharpe"])


def test_scenario_has_its_own_lists_and_constraints():
    a = scenario("vol_long")
    a["constraints"]["max_weight"] = .25
    a["universe"].remove("ethereum")
    assert scenario("btc")["constraints"] == {}
    assert "ethereum" in scenario("marche")["universe"]
    scenario("marche")["constraints"]["max_weight"] = .1
    assert scenario("marche")["constraints"]["max_weight"] == .30


@pytest.mark.parametrize("change", [{"n": 0}, {"frequency": "never"}, {"start": "2027-01-01"},
                                    {"weighting": "?"}, {"initial": -1}, {"unknown": 3}])
def test_bad_input(config, change):
    with pytest.raises(ConfigError):
        run_backtest(config | change)


def test_current_caps_cannot_change_past(config):
    path = config["folder"] / "universe.csv"
    assets = pd.read_csv(path)
    assets["current_cap_usd"] = [1, 1000000]
    assets.to_csv(path, index=False)
    result = run_backtest(config | {"n": 1})
    assert result.targets.A.tolist() == [1, 0]


def test_missing_first_observation_of_window(config):
    # On retire le prix du 2 alors qu'on a celui du 1er. C'est un trou dans la série.
    path = config["folder"] / "prices.csv"
    prices = pd.read_csv(path)
    prices.loc[1, "A"] = np.nan
    prices.to_csv(path, index=False)
    with pytest.raises(DataError, match="2026-01-02"):
        run_backtest(config | {"n": "all"})


def test_add_a_signal_without_changing_engine(config, monkeypatch):
    from crypto_backtest import strategies

    monkeypatch.setattr(strategies, "SIGNALS", strategies.SIGNALS.copy())

    @strategies.register_signal("reversal")
    class Reversal(MomentumSignal):
        def scores(self, prices, caps):
            return -super().scores(prices, caps)

    params = config | {"signal": "reversal", "n": 1, "frequency": "daily"}
    result = run_backtest(params)
    assert result.targets.A.iloc[0] == 1  # À égalité, on choisit A avant B.
    assert result.targets.B.iloc[2] == 1


def test_custom_weighting_requests_its_history(monkeypatch):
    from crypto_backtest.strategies import WEIGHTINGS, Weighting

    # On demande ici plus de cours que le signal pour tester le choix de l'historique.
    class Risk90(Weighting):
        history = 91

        def weights(self, prices, caps):
            assert len(prices) == 91
            inv = 1 / prices.pct_change(fill_method=None).std()
            return inv / inv.sum()

    monkeypatch.setitem(WEIGHTINGS, "risk90", Risk90)
    result = run_backtest(scenario("layer1") | dict(weighting="risk90", start="2026-03-01"))
    assert np.allclose(result.targets.sum(axis=1), 1)


@pytest.mark.parametrize("change", [{"signal": "low_vol"}, {"weighting": "inverse_vol"}])
def test_volatility_needs_two_returns(config, change):
    with pytest.raises(ConfigError, match="Deux rendements"):
        run_backtest(config | change)


def test_constraint_can_be_added_by_registration(config, monkeypatch):
    from crypto_backtest.strategies import CONSTRAINTS

    class Blend:
        def __init__(self, alpha):
            self.alpha = alpha

        def apply(self, weights):
            return self.alpha * weights + (1 - self.alpha) / len(weights)

    monkeypatch.setitem(CONSTRAINTS, "blend", Blend)
    result = run_backtest(config | dict(weighting="market_cap", constraints={"blend": .5}))
    assert list(result.targets.iloc[0]) == pytest.approx([.60, .40])


def test_trades_when_switching_positions(config):
    params = config | dict(n=1, frequency="daily", fee_bps=10)
    r = run_backtest(params)
    assert r.orders.iloc[0].eq(0).all()
    assert r.orders.at["2026-01-06", "A"] == pytest.approx(-110)
    assert r.orders.at["2026-01-06", "B"] == pytest.approx(110 - r.track.fees.at["2026-01-06"])
    assert np.allclose(r.orders.abs().sum(axis=1), r.track.traded)
