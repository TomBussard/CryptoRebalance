"""On vérifie que les résultats affichés et exportés correspondent à ceux du moteur."""

import json
from io import BytesIO
from zipfile import ZipFile

import pandas as pd
import pytest

from app import app
from crypto_backtest import run_backtest
from crypto_backtest.study import PERIODS


def test_pages_and_files():
    client = app.test_client()
    assert "<h1>Faible volatilité filtrée</h1>" in client.get("/").text
    assert "1,064" in client.get("/comparaison").text
    assert "1,261" in client.get("/comparaison?period=2026").text
    study = client.get("/etude").text
    assert "2 181 fenêtres" in study and "186,51 points" in study
    assert "47,11 %" in study and "57,27 %" in study
    assert "28,33 points" in client.get("/etude?period=2026").text
    assert "18 actifs" in client.get("/donnees").text
    with client.get("/rapport") as report:
        assert report.data.startswith(b"%PDF")
    for name in ("prices", "caps", "universe"):
        with client.get(f"/donnees/{name}") as response:
            assert response.mimetype == "text/csv"
    assert client.get("/donnees/autre").status_code == 404


def test_study_download():
    response = app.test_client().get("/export?study=1")
    with ZipFile(BytesIO(response.data)) as archive:
        assert {"annees.csv", "long_terme.csv", "robustesse.csv", "croisement.csv", "exclusions.csv"} <= set(archive.namelist())
        assert len(pd.read_csv(archive.open("annees.csv"))) == 7


def test_multiple_years_and_archive_limit():
    client = app.test_client()
    dashboard = client.get("/?preset=vol_filtre").text
    assert "data-year=\"2021\"" in dashboard
    assert "data-period=\"2021\"" in dashboard and "186,51" in dashboard
    assert client.get("/?preset=marche&start=2020-01-01").status_code == 400
    assert client.get("/?preset=vol_long&start=2020-01-01").status_code == 200


def test_without_reference():
    client = app.test_client()
    single = client.get("/?preset=btc&ref=none&start=2026-01-01")
    assert single.status_code == 200 and 'id="contribution-year"' not in single.text
    with ZipFile(BytesIO(client.get("/export?preset=btc&ref=none").data)) as archive:
        assert len(archive.namelist()) == 8
        assert all(path.startswith("simulation/") for path in archive.namelist())


def test_custom_export():
    query = "space=custom&asset=bitcoin&asset=ethereum&n=2&limit=60&rate=2&initial=500&fee_bps=25"
    response = app.test_client().get("/export?" + query)
    with ZipFile(BytesIO(response.data)) as archive:
        assert "reference_btc/track_record.csv" in archive.namelist()
        config = json.loads(archive.read("simulation/config.json"))
        assert config["universe"] == ["bitcoin", "ethereum"]
        assert config["risk_free"] == pytest.approx(0.02)
        assert config["fee_bps"] == 25
        assert "simulation/contributions.csv" in archive.namelist()
        data = pd.read_csv(archive.open("simulation/track_record.csv"))
        assert data.value.iloc[0] == 500
        assert data.value.iloc[-1] == pytest.approx(run_backtest(config).track.value.iloc[-1])


@pytest.mark.parametrize("period", PERIODS)
def test_comparison_links(period):
    html = app.test_client().get("/comparaison?period=" + period).text
    start, end = PERIODS[period]
    assert html.count(f"start={start}&amp;end={end}") == 4
    assert "Sans BNB" in html and "width:49.0%" in html and "width:[]" not in html


def test_decision_date_and_export():
    client = app.test_client()
    response = client.get("/?preset=marche&date=2026-07-01")
    assert response.status_code == 200 and 'id="decision" open' in response.text
    with ZipFile(BytesIO(client.get("/export?preset=marche").data)) as z:
        orders = pd.read_csv(z.open("simulation/orders.csv"), index_col=0)
        assert orders.loc["2026-07-01","ADA"] < 0 < orders.loc["2026-07-01","LINK"]
    assert client.get("/comparaison?period=autre").status_code == 404


@pytest.mark.parametrize("query", ["preset=inconnu", "n=2&limit=40", "window=999", "start=2027-01-01",
                                  "date=2001-01-01", "trend_days=75", "start=2020-01-01T00:00", "rate=inf"])
def test_parameters_error(query):
    response = app.test_client().get("/?" + query)
    assert response.status_code == 400
    assert "Simulation impossible" in response.text


def test_strategy_menu():
    html = app.test_client().get("/").text
    menu = html.split('name="preset">')[1].split("</select>")[0]
    assert menu.count("<option") == 9
    assert "frais" not in menu and "vol_filtre" not in menu
    assert 'value="vol_long" selected' in menu
    assert 'value="0.10"' in html and "0,10 % par ordre" in html


@pytest.mark.parametrize("enabled", [True, False])
def test_fee_comparison(enabled):
    # On ne change ni les actifs ni les dates entre les deux simulations.
    params = dict(preset="marche", ref="fees", initial=500, fee_pct="0,125")
    if enabled:
        params["fees"] = "on"
    response = app.test_client().get("/export", query_string=params)
    with ZipFile(BytesIO(response.data)) as archive:
        other = "reference_sans_frais" if enabled else "reference_avec_frais"
        paid, free = ("simulation", other) if enabled else (other, "simulation")
        config = json.loads(archive.read(paid + "/config.json"))
        assert config["fee_bps"] == 12.5
        assert json.loads(archive.read(free + "/config.json")) == config | {"fee_bps": 0}
        assert archive.read(paid + "/target_weights.csv") == archive.read(free + "/target_weights.csv")
        net = pd.read_csv(archive.open(paid + "/track_record.csv"))
        gross = pd.read_csv(archive.open(free + "/track_record.csv"))
        assert gross.fees.sum() == 0 < net.fees.sum()
        assert net.fees.tolist() == pytest.approx(net.traded * 0.00125)
        assert gross.value.iloc[0] == net.value.iloc[0] == 500
        assert gross.value.iloc[-1] > net.value.iloc[-1]


def test_fees_on_benchmark():
    client = app.test_client()
    for query, rate in [("fees=on", 10), ("fees=on&fee_pct=0.25", 25), ("fee_pct=0.25", 0)]:
        response = client.get("/export?preset=marche&ref=marche_egal&" + query)
        with ZipFile(BytesIO(response.data)) as archive:
            for name in ("simulation", "reference_marche_egal"):
                assert json.loads(archive.read(name + "/config.json"))["fee_bps"] == rate


@pytest.mark.parametrize("percent", ["0", "-1", "1.01", "nan", "inf", "abc"])
def test_invalid_fees(percent):
    response = app.test_client().get("/?fees=on&fee_pct=" + percent)
    assert response.status_code == 400
