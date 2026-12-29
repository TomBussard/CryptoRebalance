"""On utilise le même lecteur de CSV pour les données fournies et celles qu'on télécharge."""

from abc import ABC, abstractmethod
from datetime import timedelta

import numpy as np
import pandas as pd

from .config import ROOT
from .errors import DataError
from .sample import GROUPS

DAY = timedelta(days=1)


def first_day(config, strategy):
    """On remonte avant le début du test pour pouvoir investir dès le premier jour."""
    needed = strategy.exposure.history if strategy.exposure else 0
    return config.start - max(strategy.history, needed) * DAY


def read_mvrv(config):
    """On garde l'historique utile, jusqu'au dernier chiffre connu à la date de fin."""
    try:
        table = pd.read_csv(config.folder / "mvrv.csv", index_col="date")
        table.index = pd.to_datetime(table.index, format="%Y-%m-%d")
        if table.empty or table.index.hasnans or table.index.has_duplicates:
            raise DataError("Le fichier MVRV est vide ou comporte des dates absentes ou en double.")
        last = config.end - config.mvrv_lag * DAY
        series = table.sort_index().loc[:last, "mvrv"].astype(float)
    except (OSError, KeyError, ValueError, TypeError, OverflowError) as exc:
        raise DataError(f"Lecture du MVRV impossible : {exc}") from exc
    # On réserve au moins deux ans à l'initialisation des moyennes exponentielles.
    if series.empty or series.index[0] > config.start - 730 * DAY or series.index[-1] < last:
        raise DataError("L'historique du MVRV ne couvre pas la période demandée.")
    if len(series) != (last - series.index[0]).days + 1 or not (np.isfinite(series) & (series > 0)).all():
        raise DataError("Le MVRV doit être positif et renseigné chaque jour.")
    return series


class DataSource(ABC):
    @abstractmethod
    def load(self, config, strategy):
        """On renvoie les prix, les capitalisations si besoin et la série du BTC pour la règle d'exposition."""


class CsvDataSource(DataSource):
    def symbols(self, config, assets):
        if isinstance(config.universe, str):
            selected = assets[assets.theme == config.universe]
            if selected.empty:
                raise DataError(f"Thème absent : {config.universe}.")
        else:
            missing = set(config.universe) - set(assets.coin_id)
            if missing:
                raise DataError(f"Actifs absents : {', '.join(sorted(missing))}.")
            selected = assets[assets.coin_id.isin(config.universe)]
        mapping = selected[["coin_id", "symbol"]].drop_duplicates()
        if mapping.isna().any().any() or mapping.coin_id.duplicated().any() or mapping.symbol.duplicated().any():
            raise DataError("Correspondance ambiguë entre les actifs et les paires.")
        if "USDT" in mapping.symbol.values:
            raise DataError("Le symbole USDT est réservé aux liquidités.")
        return sorted(mapping.symbol)

    def read_table(self, path, symbols):
        table = pd.read_csv(path, index_col="date")
        table.index = pd.to_datetime(table.index, format="%Y-%m-%d")
        if table.index.has_duplicates or table.index.hasnans:
            raise DataError(f"Date manquante ou en double dans {path.name}.")
        return table[symbols].astype(float).sort_index()

    def load(self, config, strategy):
        try:
            assets = pd.read_csv(config.folder / "universe.csv")
            symbols = self.symbols(config, assets)
            first = first_day(config, strategy)
            needs_btc = strategy.exposure and strategy.exposure.needs_btc
            calendar = pd.date_range(first, config.end, name="date")
            required = sorted(set(symbols) | {"BTC"}) if needs_btc else symbols
            table = self.read_table(config.folder / "prices.csv", required)
            prices = table.reindex(calendar)
            # On vérifie la première date attendue pour repérer aussi une première ligne manquante.
            metadata = assets.drop_duplicates("symbol").set_index("symbol")
            for symbol in required:
                first_known = table[symbol].first_valid_index()
                if "first_expected" in metadata and symbol in metadata.index:
                    first_known = pd.Timestamp(metadata.at[symbol, "first_expected"])
                if pd.isna(first_known):
                    raise DataError(f"Première clôture inconnue pour {symbol}.")
                series = prices[symbol]
                invalid = (series <= 0) | np.isinf(series)
                # Avant la cotation on peut avoir des cases vides. Après, il faut un prix par jour.
                invalid |= series.isna() & (calendar >= first_known)
                invalid |= series.notna() & (calendar < first_known)
                if invalid.any():
                    day = invalid.idxmax()
                    raise DataError(f"Clôture absente ou invalide pour {symbol} le {day.date()}.")
            caps = None
            if strategy.needs_caps:
                caps = self.read_table(config.folder / "caps.csv", symbols)
            btc = prices["BTC"] if needs_btc else pd.Series(index=calendar, dtype=float)
            return prices[symbols], caps, btc
        except (OSError, KeyError, ValueError, TypeError, OverflowError, AttributeError) as exc:
            raise DataError(f"Lecture CSV impossible : {exc}") from exc


class ApiDataSource(DataSource):
    def load(self, config, strategy):
        from .collect import Collector, utc_now

        if config.folder.resolve() == (ROOT / "donnees").resolve():
            raise DataError("Choisissez un autre dossier pour préserver le jeu fourni.")
        first = first_day(config, strategy)
        today = utc_now().tz_localize(None).normalize()
        if strategy.needs_caps and config.start - 2 * DAY < today - 364 * DAY:
            raise DataError("Capitalisations hors des 365 derniers jours. Utilisez une archive CSV datée.")
        if isinstance(config.universe, str):
            groups = {config.universe: GROUPS.get(config.universe, [])}
        else:
            groups = {"": config.universe}
        if strategy.exposure and strategy.exposure.needs_btc and not any("bitcoin" in ids for ids in groups.values()):
            # On peut avoir besoin du cours du BTC sans vouloir en acheter, par exemple en DeFi.
            groups[""] = groups.get("", []) + ["bitcoin"]
        Collector().download(config.folder, groups, first, config.end, strategy.needs_caps,
                             bool(strategy.exposure and strategy.exposure.needs_mvrv))
        return CsvDataSource().load(config, strategy)
