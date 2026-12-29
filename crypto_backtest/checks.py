"""On compare un échantillon de nos prix aux archives publiques de Binance."""

from hashlib import sha256
from io import BytesIO
from zipfile import BadZipFile, ZipFile

import pandas as pd
import requests

from .config import ROOT
from .errors import DataError


def verify_archive(prices, symbol, period):
    # Avec 2026-01 on prend le mois entier, avec 2026-01-15 on prend une seule journée.
    frequency = "monthly" if len(period) == 7 else "daily"
    pair = symbol + "USDT"
    url = (f"https://data.binance.vision/data/spot/{frequency}/klines/"
           f"{pair}/1d/{pair}-1d-{period}.zip")
    try:
        archive = requests.get(url, timeout=25)
        archive.raise_for_status()
        checksum = requests.get(url + ".CHECKSUM", timeout=25)
        checksum.raise_for_status()
        # On vérifie d'abord que le fichier téléchargé correspond à celui publié par Binance.
        if sha256(archive.content).hexdigest() != checksum.text.split()[0]:
            raise DataError(f"Archive endommagée pour {symbol} en {period}.")
        with ZipFile(BytesIO(archive.content)) as file:
            with file.open(f"{pair}-1d-{period}.csv") as stream:
                raw = pd.read_csv(stream, header=None, usecols=[0, 4], names=["time", "close"])
        # En janvier 2025, Binance est passé des millisecondes aux microsecondes pour ces archives.
        unit = "us" if period >= "2025-01" else "ms"
        dates = pd.to_datetime(raw.time, unit=unit)
        observed = raw.set_index(dates).close
        expected = prices.loc[prices.index.strftime("%Y-%m-%d").str.startswith(period), symbol].dropna()
        if expected.empty or not observed.equals(expected):
            raise DataError(f"Écart de clôture pour {symbol} en {period}.")
        return dict(symbol=symbol, period=period, close_matches=len(expected), sha256_ok=True, source=url)
    except (requests.RequestException, BadZipFile, KeyError, ValueError, IndexError) as exc:
        raise DataError(f"Vérification impossible pour {symbol} en {period} : {exc}") from exc


def check_prices(folder):
    prices = pd.read_csv(ROOT / "donnees" / "prices.csv", index_col="date", parse_dates=True)
    cases = [(symbol, "2026-01") for symbol in prices]
    cases += [("BTC", "2017-08"), ("BNB", "2017-11"), ("BCH", "2019-11"),
              ("BTC", "2020-03"), ("ETH", "2021-11"), ("SOL", "2022-11"),
              ("LINK", "2023-03"), ("BTC", "2024-02"), ("XRP", "2025-01"),
              ("BTC", "2026-11"), ("BTC", "2026-12-20"), ("ETH", "2026-12-20")]
    rows = [verify_archive(prices, symbol, period) for symbol, period in cases]
    folder.mkdir(exist_ok=True, parents=True)
    table = pd.DataFrame(rows)
    table.to_csv(folder / "controle_archives.csv", index=False)
    return int(table.close_matches.sum())
