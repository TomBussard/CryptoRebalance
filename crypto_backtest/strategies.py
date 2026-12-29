"""On choisit les actifs, on répartit le capital entre eux, puis on fixe la part investie."""

from abc import ABC, abstractmethod
from math import isfinite

import numpy as np
import pandas as pd

from .errors import ConfigError, ConstraintError, DataError
from .exposure import EXPOSURES
from .trials import EXTRA_RULES

SIGNALS = {}


def register_signal(name):
    """On associe le nom du signal à sa classe dès qu'on importe le module."""
    def register(cls):
        SIGNALS[name] = cls
        return cls
    return register


class Signal(ABC):
    needs_caps = False

    def __init__(self, window):
        self.window = window
        # Pour mesurer un rendement sur 30 jours, on a besoin de 31 cours.
        self.history = window + 1

    @abstractmethod
    def scores(self, prices, caps):
        """On classe les actifs du plus grand score au plus petit."""


@register_signal("market_cap")
class SizeSignal(Signal):
    needs_caps = True

    def __init__(self, window):
        super().__init__(window)
        self.history = 1

    def scores(self, prices, caps):
        return caps


@register_signal("momentum")
class MomentumSignal(Signal):
    def scores(self, prices, caps):
        return prices.iloc[-1] / prices.iloc[-1 - self.window] - 1


def volatility_history(window):
    if window < 2:
        raise ConfigError("Deux rendements au moins sont requis pour une volatilité.")
    return window + 1


def volatility(prices, window):
    returns = prices.tail(window + 1).pct_change(fill_method=None)
    return returns.std(ddof=1)


@register_signal("low_vol")
class LowVolSignal(Signal):
    def __init__(self, window):
        super().__init__(window)
        self.history = volatility_history(window)

    def scores(self, prices, caps):
        # On change le signe pour que la volatilité la plus faible arrive en tête.
        return -volatility(prices, self.window)


class Weighting(ABC):
    needs_caps = False
    history = 1

    def __init__(self, window):
        self.window = window

    @abstractmethod
    def weights(self, prices, caps):
        """On répartit le capital entre les seuls actifs retenus."""


class EqualWeight(Weighting):

    def weights(self, prices, caps):
        return pd.Series(1 / len(prices.columns), index=prices.columns)


class CapWeight(Weighting):
    needs_caps = True

    def weights(self, prices, caps):
        return caps / caps.sum()


class InverseVolWeight(Weighting):
    def __init__(self, window):
        super().__init__(window)
        self.history = volatility_history(window)

    def weights(self, prices, caps):
        vol = volatility(prices, self.window)
        if (vol <= 0).any() or vol.isna().any():
            raise ConstraintError("Impossible d'inverser une volatilité nulle ou indéfinie.")
        # Si A est deux fois moins volatil que B, on lui donne deux fois plus de poids.
        inverse = 1 / vol
        return inverse / inverse.sum()


class MaxWeight:
    def __init__(self, limit):
        if isinstance(limit, bool) or not isfinite(limit) or not 0 < limit <= 1:
            raise ConfigError("Le plafond doit être compris entre 0 exclu et 1 inclus.")
        self.limit = limit

    def apply(self, weights):
        if self.limit * len(weights) < 1 - 1e-12:
            raise ConstraintError("Plafond impossible : N × plafond doit atteindre 100 %.")
        weights = weights.copy()
        # On répartit l'excédent entre les autres lignes. Si l'une d'elles dépasse
        # le plafond à son tour, on recommence en la laissant au plafond.
        while weights.max() > self.limit + 1e-12:
            free = weights < self.limit
            weights.loc[~free] = self.limit
            remaining = 1 - weights.loc[~free].sum()
            available = weights.loc[free].sum()
            if available <= 0:
                raise ConstraintError("Le plafond ne permet pas de répartir le capital sur les poids positifs.")
            weights.loc[free] *= remaining / available
        return weights


WEIGHTINGS = {"equal": EqualWeight, "market_cap": CapWeight, "inverse_vol": InverseVolWeight}
CONSTRAINTS = {"max_weight": MaxWeight}


class Strategy:
    def __init__(self, config):
        self.config = config
        try:
            self.signal = SIGNALS[config.signal](config.window)
            self.weighting = WEIGHTINGS[config.weighting](config.window)
            self.exposure = None
            if config.exposure:
                rule = (EXPOSURES | EXTRA_RULES)[config.exposure]
                self.exposure = rule(config.trend_days)
                self.exposure.check(config)
            self.rules = [CONSTRAINTS[k](v) for k, v in config.constraints.items()]
        except KeyError as exc:
            raise ConfigError(f"Brique inconnue : {exc}") from exc
        self.needs_caps = self.signal.needs_caps or self.weighting.needs_caps
        # Par exemple, on peut classer sur 30 jours et calculer les poids sur 90 jours.
        self.history = max(config.min_history, self.signal.history, self.weighting.history)

    def target(self, prices, caps):
        scores = self.signal.scores(prices, caps)
        if not np.isfinite(scores).all():
            raise DataError("Un score est manquant ou infini.")
        if not scores.index.is_unique or set(scores.index) != set(prices.columns):
            raise DataError("Le signal doit fournir un score pour chaque actif admissible.")
        # À score égal, on garde l'ordre alphabétique des symboles.
        ranking = scores.sort_index().sort_values(ascending=False, kind="stable")
        selected = ranking.index if self.config.n == "all" else ranking.head(self.config.n).index
        selected_caps = caps.loc[selected] if self.needs_caps else None
        weights = self.weighting.weights(prices[selected], selected_caps)
        for rule in self.rules:
            weights = rule.apply(weights)
        if not weights.index.is_unique or set(weights.index) != set(selected):
            raise ConstraintError("La pondération doit couvrir exactement les actifs retenus.")
        if (weights < 0).any() or not np.isfinite(weights).all() or abs(weights.sum() - 1) > 1e-10:
            raise ConstraintError("Poids invalides pour un portefeuille long-only.")
        return weights, ranking
