"""On crée une petite archive avec un seul cours pour pouvoir tester la vérification hors ligne."""

from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pandas as pd
import pytest

from crypto_backtest import DataError
from crypto_backtest.checks import verify_archive


@pytest.mark.parametrize("year, scale", [(2024, 1000), (2025, 1_000_000)])
def test_archive_units_and_price(monkeypatch, year, scale):
    day = f"{year}-01-01"
    prices = pd.DataFrame({"BTC": [15.5]}, index=pd.to_datetime([day]))
    stamp = int(prices.index[0].timestamp() * scale)
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr(f"BTCUSDT-1d-{day}.csv", f"{stamp},12,20,10,15.5,50\n")
    raw = data.getvalue()
    response = SimpleNamespace(content=raw, text=sha256(raw).hexdigest(), raise_for_status=lambda: None)
    monkeypatch.setattr("crypto_backtest.checks.requests.get", lambda url, timeout: response)
    assert verify_archive(prices, "BTC", day)["close_matches"] == 1
    with pytest.raises(DataError, match="Écart de clôture"):
        verify_archive(prices * 2, "BTC", day)
    response.text = "somme incorrecte"
    with pytest.raises(DataError, match="endommagée"):
        verify_archive(prices, "BTC", day)
