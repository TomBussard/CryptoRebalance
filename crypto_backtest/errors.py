"""Erreurs que l'utilisateur du moteur peut intercepter."""


class BacktestError(Exception):
    """Erreur commune au projet."""


class ConfigError(BacktestError):
    """Les paramètres sont incohérents."""


class DataError(BacktestError):
    """Une donnée requise manque ou la source est indisponible."""


class ConstraintError(BacktestError):
    """On ne peut pas construire le portefeuille demandé."""
