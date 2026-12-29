"""On décide quelle part du portefeuille reste investie. Le reste attend en USDT."""

from abc import ABC, abstractmethod

import numpy as np
import pandas as pd

from .errors import ConfigError

EXPOSURES = {}
MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY, SATURDAY, SUNDAY = range(7)


def register_exposure(name):
    """Même principe que pour les signaux : on associe un nom à une classe."""
    def register(cls):
        EXPOSURES[name] = cls
        return cls
    return register


class Exposure(ABC):
    """On multiplie les poids du panier par une part comprise entre 0 et 1.

    Un ordre passé à la clôture de J rapporte la variation de J à J+1. On regarde donc
    le calendrier de J+1, qu'on connaît d'avance, et des cours arrêtés à J−1.
    """
    columns = ("panier",)
    history = 1
    needs_mvrv = False
    needs_btc = True
    # Une règle quotidienne peut changer la part investie entre deux sélections d'actifs.
    daily = True

    def __init__(self, days):
        self.days = days

    def plan(self, btc, mvrv=None, lag=1):
        """Une colonne pour le panier, plus une colonne BTC pour les essais de rotation."""
        held = btc.index.shift(1, freq="D")
        if self.needs_mvrv:
            # On décale les dates, pas les lignes. Le dernier relevé reste utilisable le lendemain.
            mvrv = mvrv.shift(lag, freq="D")
        parts = self.decide(held, btc.shift(1), mvrv)
        if isinstance(parts, pd.Series):
            parts = parts.to_frame("panier")
        if not isinstance(parts, pd.DataFrame) or not parts.index.equals(btc.index):
            raise ConfigError("La règle d'exposition doit fournir une ligne par date.")
        if set(parts.columns) != set(self.columns) or not parts.columns.is_unique:
            raise ConfigError("Les colonnes d'exposition ne correspondent pas aux allocations.")
        parts = parts.astype(float)
        if (parts < 0).any().any() or (parts.sum(axis=1) > 1 + 1e-12).any():
            raise ConfigError("La part investie doit rester comprise entre 0 et 100 %.")
        return parts.clip(upper=1)

    def check(self, config):
        """Les règles de rotation précisent les portefeuilles qu'elles acceptent."""

    def shares(self, btc, mvrv=None):
        """Part totale en cryptos, à partir de la série brute du MVRV."""
        return self.plan(btc, mvrv).sum(axis=1, skipna=False)

    def allocate(self, weights, parts):
        target = weights * parts["panier"]
        target["USDT"] = 1 - parts["panier"]
        return target

    @abstractmethod
    def decide(self, held, known, mvrv):
        """held contient les jours détenus et known la clôture BTC de la veille de la décision."""

    def details(self, btc):
        """On peut ajouter au résultat les séries qui expliquent la décision."""
        return {}


def average_momentum(known, windows):
    """On fait la moyenne des rendements sur plusieurs durées."""
    moves = [known / known.shift(days) - 1 for days in windows]
    return pd.concat(moves, axis=1).mean(axis=1, skipna=False)


@register_exposure("btc_trend")
class BtcTrend(Exposure):
    """On reste en USDT tant que le BTC ne dépasse pas sa moyenne aux dates de sélection."""
    daily = False

    def __init__(self, days):
        super().__init__(days)
        self.history = days

    def decide(self, held, known, mvrv):
        return known > known.rolling(self.days).mean()

    def details(self, btc):
        known = btc.shift(1)
        return {"btc_previous": known, "btc_average": known.rolling(self.days).mean()}


@register_exposure("mvrv_trend")
class MvrvTrend(Exposure):
    """On est investi quand le MVRV dépasse ses moyennes exponentielles.

    Le MVRV divise la capitalisation du BTC par la valeur de ses jetons à leur dernier transfert.
    """
    needs_mvrv = True
    needs_btc = False
    groups = (((1, 30), (1, 60)), ((3, 90), (3, 120), (3, 180)))

    def decide(self, held, known, mvrv):
        def above(fast, slow):
            return (mvrv.ewm(span=fast, adjust=False).mean()
                    > mvrv.ewm(span=slow, adjust=False).mean()).astype(float)
        # On garde les votes pour pouvoir reconstituer la décision dans le journal.
        self.level = mvrv
        self.short, self.long = [sum(above(*pair) for pair in group) for group in self.groups]
        share = (self.short / 2 + self.long / 3) / 2
        return share.reindex(known.index)

    def details(self, btc):
        return {"mvrv_known": self.level, "votes_short": self.short, "votes_long": self.long}


@register_exposure("month_of_year")
class MonthOfYear(Exposure):
    """On combine les débuts et fins de trimestre et d'année."""
    windows = (15, 30, 45, 60, 90, 180, 360)
    history = 362

    def decide(self, held, known, mvrv):
        month = held.month
        signs = [np.sign(known / known.shift(w) - 1) for w in self.windows]
        # On borne le vote entre 0 et 1 : ni vente à découvert, ni levier.
        trend = (sum(signs) / np.sqrt(len(signs))).clip(0, 1)
        return (0.29 * month.isin([1, 4, 7, 10]) + 0.13 * month.isin([1, 2, 3])
                + 0.29 * month.isin([3, 6, 12]) * trend + 0.29 * month.isin([11, 12]) * trend)


@register_exposure("turn_of_month")
class TurnOfMonth(Exposure):
    """On moyenne quatre définitions du passage d'un mois à l'autre."""
    windows = (15, 30, 45, 60, 90)
    history = 92

    def decide(self, held, known, mvrv):
        left = held.days_in_month - held.day
        before = left.isin([1, 2, 3])
        after = held.day <= 2
        rising = average_momentum(known, self.windows) > 0
        score = sum((known >= known.shift(w)).astype(float) for w in self.windows) / len(self.windows)
        return sum([(before | (left == 0) | after).astype(float),
                    (before | after).astype(float),
                    ((before & rising) | after).astype(float),
                    before + (held.day <= 6) * score]) / 4


@register_exposure("weekday")
class Weekday(Exposure):
    """On évite le jeudi et le dimanche, avec une moitié du capital par horizon de momentum positif."""
    days_held = (MONDAY, TUESDAY, WEDNESDAY, FRIDAY, SATURDAY)
    short = (2, 3, 5, 7, 14, 21, 28)
    long = (15, 30, 45, 60, 90)
    history = 92

    def decide(self, held, known, mvrv):
        votes = [(average_momentum(known, w) > 0).astype(float) for w in (self.short, self.long)]
        return sum(votes) / 2 * held.weekday.isin(self.days_held)
