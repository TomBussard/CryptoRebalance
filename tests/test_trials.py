"""On vérifie les dates des signaux, les essais de calendrier et leurs comparaisons."""

import numpy as np
import pandas as pd
import pytest

from app import app
from crypto_backtest import ConfigError, DataError, run_backtest
from crypto_backtest.config import ROOT, Config
from crypto_backtest.data import DAY, read_mvrv
from crypto_backtest.exposure import EXPOSURES, Exposure
from crypto_backtest.sample import CONTROL, TRIALS, scenario
from crypto_backtest.study import RULE_PERIODS, comparison, gross_return, timing
from crypto_backtest.trials import FourthFriday, LastFriday

DATA = ROOT / "donnees"


@pytest.mark.parametrize("lag", [1, 2])
@pytest.mark.parametrize("key", ["mvrv_ema", "mvrv_zscore"])
def test_mvrv_veille_suffit(tmp_path, lag, key):
    # Le MVRV ne demande pas le cours du BTC si le portefeuille ne contient que de l'ETH.
    config = scenario(key) | dict(start="2024-01-01", end="2024-04-30", mvrv_lag=lag, universe=["ethereum"])
    expected = run_backtest(config)
    for name in ("prices", "universe"):
        table = pd.read_csv(DATA / f"{name}.csv").drop(columns="BTC", errors="ignore")
        table.to_csv(tmp_path / f"{name}.csv", index=False)
    mvrv = pd.read_csv(DATA / "mvrv.csv", index_col="date", parse_dates=True)
    last = pd.Timestamp(config["end"]) - lag * DAY
    mvrv.loc[:last].to_csv(tmp_path / "mvrv.csv")
    result = run_backtest(config | {"folder": tmp_path})
    pd.testing.assert_frame_equal(result.track, expected.track)
    assert np.allclose(result.weights.sum(axis=1), 1)
    mvrv.loc[:last].iloc[:-1].to_csv(tmp_path / "mvrv.csv")
    with pytest.raises(DataError):
        run_backtest(config | {"folder": tmp_path})


@pytest.mark.parametrize("rows", ["", "jour,2", "2020-01-01,1\n2020-01-01,2", ",1"])
def test_fichier_mvrv_incomplet(tmp_path, rows):
    (tmp_path / "mvrv.csv").write_text("date,mvrv\n" + rows, encoding="utf-8")
    with pytest.raises(DataError, match="MVRV"):
        read_mvrv(Config(**scenario("vol_mvrv"), folder=tmp_path))


def test_decalage_mvrv():
    config = scenario("vol_mvrv") | {"end": "2021-01-01"}

    def part(result):
        return result.targets.USDT.reindex(result.track.index, method="ffill")

    normal = part(run_backtest(config))
    delayed = part(run_backtest(config | {"mvrv_lag": 2}))
    assert normal.nunique() > 2
    assert np.allclose(normal.iloc[:-1], delayed.iloc[1:])
    with pytest.raises(ConfigError):
        run_backtest(config | {"mvrv_lag": 0})


def test_votes_et_ratio_mvrv_dans_le_journal():
    result = run_backtest(scenario("vol_mvrv") | dict(end="2020-06-30", mvrv_lag=2))
    dates = result.targets.index
    details = result.track.loc[dates]
    levels = pd.read_csv(DATA / "mvrv.csv", index_col="date", parse_dates=True).mvrv
    assert np.allclose(details.mvrv_known, levels.loc[dates - 2 * DAY])
    share = (details.votes_short / 2 + details.votes_long / 3) / 2
    assert np.allclose(share, 1 - result.targets.USDT)


def test_mvrv_constant_indefini(tmp_path):
    for name in ("prices", "universe"):
        (tmp_path / f"{name}.csv").write_bytes((DATA / f"{name}.csv").read_bytes())
    flat = pd.DataFrame({"mvrv": 1.0}, index=pd.date_range("2016-01-01", "2020-02-01"))
    flat.to_csv(tmp_path / "mvrv.csv", index_label="date")
    with pytest.raises(DataError, match="écart-type"):
        run_backtest(scenario("mvrv_zscore") | dict(folder=tmp_path, end="2020-02-01"))


def test_exposition_absente(monkeypatch):
    class Missing(Exposure):
        def decide(self, held, known, mvrv):
            return pd.Series(np.nan, index=known.index)

    monkeypatch.setitem(EXPOSURES, "incomplete", Missing)
    with pytest.raises(DataError, match="part investie"):
        run_backtest(scenario("btc") | dict(exposure="incomplete", end="2020-01-10"))


def test_part_risquee_et_derniere_cloture():
    seasonal = run_backtest(scenario("cal_saison") | {"end": "2020-05-01"})
    assert comparison({"btc": seasonal}).loc["btc", "effective_n"] == pytest.approx(1)
    # Le mercredi soir on est en réserve pour le jeudi. Le jeudi soir on rachète pour vendredi.
    result = run_backtest(scenario("cal_semaine") | dict(start="2024-01-03", end="2024-01-04"))
    assert result.weights.USDT.tolist() == [1, 0]
    assert result.exposure == 0


@pytest.mark.parametrize("key", [*TRIALS, *CONTROL])
def test_essais_long_only(key):
    result = run_backtest(scenario(key) | dict(start="2024-01-01", end="2024-06-30"))
    for weights in (result.targets, result.weights):
        assert np.isfinite(weights).all().all() and (weights >= 0).all().all()
        assert np.allclose(weights.sum(axis=1), 1)
    assert np.allclose(result.contributions.sum(axis=1).cumsum(), result.track.base_100 / 100 - 1)


def test_date_de_classement_et_panier():
    result = run_backtest(scenario("cal_rotation") | dict(start="2024-01-01", end="2024-01-20"))
    assert result.track.selection_date.nunique() == 1
    assert len(result.targets) > 1 and len(result.scores.drop_duplicates()) == 1
    assert "ETH" not in result.targets
    assert result.targets.BTC.loc["2024-01-07"] == 1
    assert result.targets.loc["2024-01-05", ["BTC", "USDT"]].sum() == 0
    with pytest.raises(ConfigError):
        run_backtest(scenario("cal_rotation") | {"n": 3})


def test_cinquieme_vendredi():
    days = pd.to_datetime(["2024-02-01", "2024-03-01"])
    assert FourthFriday(200).friday(days).day.tolist() == [23, 22]
    assert LastFriday(200).friday(days).day.tolist() == [23, 29]


def test_frais_et_ecart_net():
    config = scenario("cal_rotation") | {"end": "2020-06-01"}
    paid = run_backtest(config)
    free = run_backtest(config | {"fee_bps": 0})
    assert gross_return(paid.track) == pytest.approx(free.metrics["annual_return"])
    gap = timing(paid.track, free.track)
    assert gap["timing_annual"] < 0 and gap["timing_t"] < 0


def test_essais_dans_interface():
    client = app.test_client()
    rows = pd.read_csv(ROOT / "resultats" / "essai_regles.csv")
    for period, (start, end) in RULE_PERIODS.items():
        subset = rows[rows.period == period]
        assert set(subset.scenario) == {"btc", *TRIALS, *CONTROL} and len(subset) == 13
        page = client.get("/essais?horizon=" + period).text
        assert page.count(f"start={start}&amp;end={end}") == 13
        assert "mvrv_lag=2" in client.get("/comparaison?horizon=" + period).text
    for page in ["/essais", "/comparaison"]:
        assert client.get(page + "?horizon=inconnu").status_code == 404
    with client.get("/bilan") as response:
        assert response.data.startswith(b"%PDF")
