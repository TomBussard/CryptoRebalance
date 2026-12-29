"""On utilise les identifiants CoinGecko pour retrouver les mêmes actifs dans les deux sources."""

from copy import deepcopy

LAYER1 = ["bitcoin", "ethereum", "binancecoin", "solana", "cardano", "avalanche-2",
          "ripple", "litecoin", "bitcoin-cash", "tron", "stellar", "ethereum-classic"]
DEFI = ["chainlink", "uniswap", "aave", "curve-dao-token", "lido-dao", "pendle"]
GROUPS = {"layer-1": LAYER1, "decentralized-finance-defi": DEFI}
ALL_COINS = LAYER1 + DEFI

PRICE_START = "2017-08-17"
LONG_START = "2020-01-01"
START = "2026-01-01"
END = "2026-12-20"
DEFAULT_FEE = 10  # En points de base, soit 0,10 % par achat ou vente.

# On part des mêmes réglages et on indique seulement ce qui change pour chaque scénario.
BASE = dict(start=START, end=END, universe=ALL_COINS, source="csv", initial=100,
            signal="market_cap", weighting="market_cap", n=5, window=30,
            constraints={}, frequency="monthly", risk_free=0, fee_bps=0, exposure="", trend_days=200, mvrv_lag=1)

CLASSIC = {
    "marche": ("Indice de marché", dict(n=8, constraints={"max_weight": 0.30})),
    "marche_libre": ("Marché sans plafond", dict(n=8)),
    "marche_egal": ("Marché équipondéré", dict(n=8, weighting="equal")),
    "layer1": ("Layer 1 plafonné", dict(universe="layer-1", constraints={"max_weight": 0.35})),
    "egal": ("Layer 1 équipondéré", dict(universe="layer-1", weighting="equal")),
    "momentum": ("Momentum 30 j", dict(signal="momentum", weighting="equal")),
    "faible_vol": ("Faible volatilité", dict(signal="low_vol", weighting="inverse_vol")),
    "defi": ("Momentum DeFi", dict(universe="decentralized-finance-defi", n=3,
                                  signal="momentum", weighting="inverse_vol",
                                  constraints={"max_weight": 0.45})),
}

BTC = dict(universe=["bitcoin"], signal="momentum", n=1, weighting="equal")
# Avec n="all", on garde tous les actifs admissibles, quel que soit leur classement.
BASKET = dict(signal="momentum", n="all", weighting="equal")

LONG = {
    "btc": ("Bitcoin", BTC),
    "btc_filtre": ("Bitcoin filtré", BTC | {"exposure": "btc_trend"}),
    "panier": ("Panier équipondéré", BASKET),
    "panier_filtre": ("Panier équipondéré filtré", BASKET | {"exposure": "btc_trend"}),
    "mom_long": ("Momentum", CLASSIC["momentum"][1]),
    "mom_filtre": ("Momentum filtré", CLASSIC["momentum"][1] | {"exposure": "btc_trend"}),
    "vol_long": ("Faible volatilité", CLASSIC["faible_vol"][1]),
    "vol_filtre": ("Faible volatilité filtrée", CLASSIC["faible_vol"][1] | {"exposure": "btc_trend"}),
}

CROSSED = {
    "mom_inverse": ("Momentum, poids inverses", dict(signal="momentum", weighting="inverse_vol")),
    "vol_egal": ("Faible volatilité, poids égaux", dict(signal="low_vol", weighting="equal")),
}

# On garde la même sélection et les mêmes poids. Seule la part investie change.
LOW_VOL = CLASSIC["faible_vol"][1]
EXPOSED = {
    "vol_mvrv": ("Faible volatilité, tendance du MVRV", LOW_VOL | {"exposure": "mvrv_trend"}),
    "vol_saison": ("Faible volatilité, mois de l'année", LOW_VOL | {"exposure": "month_of_year"}),
    "vol_fin_mois": ("Faible volatilité, passage du mois", LOW_VOL | {"exposure": "turn_of_month"}),
    "vol_semaine": ("Faible volatilité, jours de la semaine", LOW_VOL | {"exposure": "weekday"}),
}

# Les essais de rotation isolent le BTC. Le panier associé exclut aussi ETH dans deux cas.
ALT_BASKET = BASKET | {"universe": [coin for coin in ALL_COINS if coin != "ethereum"]}
TRIALS = {
    "cal_semaine": ("Jours sans filtre", BTC | {"exposure": "days_only"}),
    "cal_semaine_mom": ("Jours et momentum", BTC | {"exposure": "weekday"}),
    "cal_weekend": ("Week-end", BTC | {"exposure": "weekend"}),
    "cal_rotation": ("Rotation BTC et altcoins", ALT_BASKET | {"exposure": "rotation"}),
    "cal_fin_mois": ("Passage du mois", BTC | {"exposure": "turn_of_month"}),
    "cal_saison": ("Mois de l'année", BTC | {"exposure": "month_of_year"}),
    "cal_expiration": ("Quatrième vendredi", BTC | {"exposure": "fourth_friday"}),
    "cal_fomc": ("Réunions de la Fed", BASKET | {"exposure": "fomc"}),
    "cal_mix": ("Mélange calendaire", ALT_BASKET | {"exposure": "calendar_mix"}),
    "mvrv_ema": ("BTC et MVRV", BTC | {"exposure": "mvrv_trend"}),
    "mvrv_zscore": ("MVRV standardisé", BTC | {"exposure": "mvrv_zscore"}),
}
CONTROL = {"cal_dernier": ("Dernier vendredi", BTC | {"exposure": "last_friday"})}

SCENARIOS = LONG | CROSSED | EXPOSED | CLASSIC | TRIALS | CONTROL


def scenario(name):
    """On prépare une configuration qu'on peut ensuite modifier librement."""
    # Sans copie profonde, enlever un actif ici le retirerait aussi des autres scénarios.
    config = deepcopy(BASE | SCENARIOS[name][1])
    if name not in CLASSIC:
        config.update(start=LONG_START, fee_bps=DEFAULT_FEE)
    return config
