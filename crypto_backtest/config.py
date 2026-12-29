from dataclasses import dataclass, field
from datetime import date
from math import isfinite
from pathlib import Path

import pandas as pd

from .errors import ConfigError

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Config:
    start: str
    end: str
    universe: list[str] | str
    signal: str = "market_cap"
    weighting: str = "market_cap"
    n: int | str = 5
    window: int = 30
    frequency: str = "monthly"
    constraints: dict = field(default_factory=dict)
    min_history: int = 31
    initial: float = 100
    risk_free: float = 0
    fee_bps: float = 0
    exposure: str = ""
    trend_days: int = 200
    mvrv_lag: int = 1
    source: str = "csv"
    folder: str | Path | None = None

    def __post_init__(self):
        if not isinstance(self.start, str) or not isinstance(self.end, str):
            raise ConfigError("Indiquez les dates sous forme de texte AAAA-MM-JJ.")
        try:
            for value in (self.start, self.end):
                if value != date.fromisoformat(value).isoformat():
                    raise ValueError
            self.start = pd.Timestamp(self.start).as_unit("ns")
            self.end = pd.Timestamp(self.end).as_unit("ns")
        except ValueError as exc:
            raise ConfigError("Dates attendues au format AAAA-MM-JJ.") from exc
        if not self.start < self.end:
            raise ConfigError("La fin doit être postérieure au début.")
        if not isinstance(self.signal, str) or not isinstance(self.weighting, str):
            raise ConfigError("Le signal et la pondération sont des noms de règles.")
        if self.source not in ("api", "csv"):
            raise ConfigError("La source doit être 'api' ou 'csv'.")
        if self.frequency not in ("daily", "weekly", "monthly"):
            raise ConfigError("Fréquence inconnue.")
        if not isinstance(self.universe, (list, str)) or not self.universe:
            raise ConfigError("Indiquez une liste d'identifiants ou un thème.")
        if isinstance(self.universe, list):
            if not all(isinstance(x, str) and x for x in self.universe):
                raise ConfigError("Identifiants CoinGecko invalides.")
            if len(self.universe) != len(set(self.universe)):
                raise ConfigError("Un actif figure deux fois dans la liste.")
        if self.n != "all" and (type(self.n) is not int or self.n < 1):
            raise ConfigError("Indiquez un nombre positif d'actifs ou 'all'.")
        for name in ("window", "min_history"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ConfigError(f"{name} doit être un entier positif.")
        if isinstance(self.initial, bool) or not isfinite(self.initial) or self.initial <= 0:
            raise ConfigError("La valeur initiale doit être positive.")
        if isinstance(self.risk_free, bool) or not isfinite(self.risk_free) or self.risk_free <= -1:
            raise ConfigError("Le taux annuel doit dépasser −100 %.")
        if not isinstance(self.constraints, dict):
            raise ConfigError("Les contraintes doivent former un dictionnaire.")
        if isinstance(self.fee_bps, bool) or not 0 <= self.fee_bps <= 100:
            raise ConfigError("Les frais doivent être compris entre 0 et 100 points de base.")
        if type(self.trend_days) is not int or self.trend_days < 2:
            raise ConfigError("La tendance du BTC se mesure sur au moins deux jours.")
        if type(self.mvrv_lag) is not int or self.mvrv_lag not in (1, 2):
            raise ConfigError("Pour le MVRV, choisissez un décalage de 1 ou 2 jours.")
        if not isinstance(self.exposure, str):
            raise ConfigError("La règle d'exposition est un nom de règle, ou un texte vide.")
        # On sépare les téléchargements des fichiers utilisés pour les résultats du rapport.
        default = "donnees" if self.source == "csv" else "cache"
        self.folder = Path(self.folder) if self.folder else ROOT / default
