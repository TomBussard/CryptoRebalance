"""On récupère les prix chez Binance et les informations sur les actifs chez CoinGecko."""

import time
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from pycoingecko import CoinGeckoAPI
from requests import RequestException

from .errors import DataError

MVRV_URL = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"


def utc_now():
    return pd.Timestamp.now(tz="UTC")


class Collector:
    """Pour les tests, on peut passer nos propres clients à la place des deux API."""

    def __init__(self, gecko=None, binance=None, interval=13):
        self.gecko = gecko or CoinGeckoAPI(retries=0)
        self.gecko.request_timeout = 25
        self.api_errors = (RequestException, ValueError)
        if binance is None:
            from binance.client import Client
            from binance.exceptions import BinanceAPIException, BinanceRequestException

            binance = Client(ping=False, requests_params={"timeout": 25})
            self.api_errors += (BinanceAPIException, BinanceRequestException)
        self.binance = binance
        self.interval = interval
        self.next_call = 0

    def request(self, method, **params):
        """On espace les appels à CoinGecko pour respecter la limite de l'accès gratuit."""
        for attempt in range(3):
            if getattr(method, "__self__", None) is self.gecko:
                time.sleep(max(0, self.next_call - time.monotonic()))
                self.next_call = time.monotonic() + self.interval
            try:
                return method(**params)
            except self.api_errors as exc:
                if attempt == 2:
                    raise DataError(f"Échec de {method.__name__} : {exc}") from exc
                # L'erreur 429 indique qu'on a fait trop de requêtes. On attend plus longtemps.
                time.sleep((30 if "429" in str(exc) else 2) * (attempt + 1))

    def pairs(self, ids):
        """Pour chaque actif, on cherche sa paire en USDT, par exemple BTCUSDT pour bitcoin."""
        result = {}
        page = 1
        while True:
            reply = self.request(self.gecko.get_exchanges_tickers_by_id,
                                 id="binance", coin_ids=ids, page=page)
            for row in reply["tickers"]:
                coin = row.get("coin_id")
                if coin in ids and row["target"] == "USDT":
                    symbol = row["base"]
                    if coin in result and result[coin] != symbol:
                        raise DataError(f"Plusieurs paires USDT pour {coin}.")
                    result[coin] = symbol
            if len(reply["tickers"]) < 100:
                break
            page += 1
        if len(set(result.values())) != len(result):
            raise DataError("Un symbole Binance correspond à plusieurs identifiants.")
        return result

    def members(self, theme, ids):
        """On s'arrête dès qu'on a retrouvé tous nos candidats dans le thème."""
        coins = {}
        page = 1
        while True:
            rows = self.request(self.gecko.get_coins_markets, vs_currency="usd",
                                category=theme, per_page=250, page=page)
            for row in rows:
                if not ids or row["id"] in ids:
                    coins[row["id"]] = row.get("market_cap")
            if len(rows) < 250 or (ids and len(coins) == len(ids)):
                return coins
            page += 1

    def universe(self, groups):
        categories = {}
        if any(groups):
            info = self.request(self.gecko.get_coins_categories_list)
            categories = {row["category_id"]: row["name"] for row in info}
        records = []
        for theme, ids in groups.items():
            if theme and theme not in categories:
                raise DataError(f"Thème CoinGecko inconnu : {theme}.")
            members = self.members(theme, ids) if theme else dict.fromkeys(ids)
            for coin, current_cap in members.items():
                records.append({"coin_id": coin, "theme": theme,
                                "category": categories.get(theme, ""),
                                "current_cap_usd": current_cap})
        if not records:
            raise DataError("Aucun actif ne correspond à la sélection.")
        frame = pd.DataFrame(records)
        ids = frame["coin_id"].unique().tolist()
        pairs = {}
        # On envoie les identifiants par petits groupes pour limiter la longueur de l'URL.
        for i in range(0, len(ids), 30):
            pairs.update(self.pairs(ids[i:i + 30]))
        frame["symbol"] = frame["coin_id"].map(pairs)
        missing = sorted(set(groups.get("", [])) - set(pairs))
        if missing:
            raise DataError(f"Paire Binance USDT absente : {missing}.")
        frame = frame.dropna(subset=["symbol"]).copy()
        missing_themes = set(groups) - set(frame.theme)
        if missing_themes:
            raise DataError(f"Aucune paire USDT pour {', '.join(sorted(missing_themes))}.")
        if frame.empty or frame.groupby("symbol")["coin_id"].nunique().max() > 1:
            raise DataError("Univers vide ou correspondance Binance ambiguë.")
        frame["pair"] = frame["symbol"] + "USDT"
        return frame

    def prices(self, pair, start, end):
        # On va jusqu'à la dernière milliseconde du dernier jour demandé.
        rows = self.request(self.binance.get_historical_klines, symbol=pair, interval="1d",
                            start_str=start.value // 10**6,
                            end_str=(end + timedelta(days=1)).value // 10**6 - 1)
        # Si le début manque, on demande à Binance quand la paire a commencé à coter.
        expected = start
        if not rows or rows[0][0] > start.value // 10**6:
            first = self.request(self.binance.get_klines, symbol=pair, interval="1d",
                                 startTime=0, limit=1)
            if not first:
                raise DataError(f"Première cotation inconnue pour {pair}.")
            expected = max(start, pd.Timestamp(first[0][0], unit="ms"))
        dates = pd.to_datetime([r[0] for r in rows], unit="ms")
        if expected <= end and (not rows or dates[0] != expected):
            raise DataError(f"Clôture absente pour {pair} le {expected.date()}.")
        prices = pd.Series([float(r[4]) for r in rows], index=dates, dtype=float)
        return prices, expected.date()

    def market_caps(self, coin):
        reply = self.request(self.gecko.get_coin_market_chart_by_id,
                             id=coin, vs_currency="usd", days=365)
        values = reply["market_caps"]
        if not values:
            raise DataError(f"Aucune capitalisation pour {coin}.")
        dates = pd.to_datetime([row[0] for row in values], unit="ms")
        caps = pd.Series([row[1] for row in values], index=dates, dtype=float)
        # On garde les points de minuit. Le dernier relevé dépend de l'heure du téléchargement.
        return caps[dates == dates.normalize()]

    def mvrv(self, end):
        """On contrôle les dates avant d'enregistrer les observations de Coin Metrics."""
        reply = self.request(requests.get, url=MVRV_URL, timeout=25, params=dict(
            assets="btc", metrics="CapMVRVCur", frequency="1d", page_size=10000,
            start_time="2016-01-01", end_time=end.strftime("%Y-%m-%d")))
        if reply.status_code != 200:
            raise DataError(f"Coin Metrics a répondu {reply.status_code}.")
        try:
            rows = reply.json()["data"]
            dates = pd.to_datetime([row["time"][:10] for row in rows], format="%Y-%m-%d")
            series = pd.Series([float(row["CapMVRVCur"]) for row in rows], index=dates, name="mvrv")
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise DataError(f"Réponse MVRV illisible : {exc}") from exc
        if series.empty or dates.has_duplicates or dates.hasnans or not dates.is_monotonic_increasing:
            raise DataError("Dates MVRV manquantes, désordonnées ou en double.")
        if not (np.isfinite(series) & (series > 0)).all() or len(dates) != (dates[-1] - dates[0]).days + 1:
            raise DataError("Série MVRV incomplète ou invalide.")
        return series

    def download(self, folder, groups, start, end, with_caps=True, with_mvrv=False):
        folder = Path(folder)
        start, end = pd.Timestamp(start), pd.Timestamp(end)
        now = utc_now()
        if end >= now.tz_localize(None).normalize():
            raise DataError("La dernière bougie doit être terminée en UTC.")
        try:
            folder.mkdir(parents=True, exist_ok=True)
            assets = self.universe(groups)
            assets["collected_utc"] = now.isoformat(timespec="seconds")
            prices, caps, expected = {}, {}, {}
            for row in assets.drop_duplicates("symbol").itertuples():
                series, first = self.prices(row.pair, start, end)
                prices[row.symbol] = series
                expected[row.symbol] = first
                if with_caps:
                    caps[row.symbol] = series if series.empty else self.market_caps(row.coin_id).loc[:end]
            assets["first_expected"] = assets.symbol.map(expected)
            mvrv = self.mvrv(end) if with_mvrv else None
            # On attend que tous les appels aient réussi avant de remplacer les CSV.
            assets.to_csv(folder / "universe.csv", index=False)
            pd.DataFrame(prices).sort_index().to_csv(folder / "prices.csv", index_label="date")
            pd.DataFrame(caps).to_csv(folder / "caps.csv", index_label="date")
            if with_mvrv:
                mvrv.to_csv(folder / "mvrv.csv", index_label="date")
        except (OSError, KeyError, TypeError, IndexError, ValueError, AttributeError, OverflowError) as exc:
            raise DataError(f"Collecte impossible : {exc}") from exc
