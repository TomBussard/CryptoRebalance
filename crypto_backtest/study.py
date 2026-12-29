"""On compare les stratégies sur les mêmes périodes et on prépare les tableaux de l'étude."""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from .config import ROOT, Config
from .engine import performance, run_backtest, simulate
from .exposure import EXPOSURES
from .sample import ALL_COINS, CLASSIC, CONTROL, END, LONG, LONG_START, START, TRIALS, scenario

# On repart de 100 à chaque date de départ, y compris au 1er janvier 2023.
PERIODS = {
    "total": (LONG_START, END),
    "debut": (LONG_START, "2022-12-31"),
    "fin": ("2023-01-01", END),
    "depuis_2022": ("2022-01-01", END),
    "2026": (START, END),
}
# On sépare les deux périodes pour voir si les conclusions se maintiennent.
# On connaît déjà ces dates au moment de la comparaison.
RULE_PERIODS = {
    "total": (LONG_START, END),
    "avant": (LONG_START, "2025-11-30"),
    "apres": ("2025-12-01", END),
}
# On applique chaque règle d'exposition aux quatre portefeuilles de prix.
BASKETS = ("btc", "panier", "mom_long", "vol_long")
COMBINATIONS = ("mom_long", "mom_inverse", "vol_egal", "vol_long")


def period_returns(values, frequency):
    """On part de la dernière clôture de la période précédente pour inclure le premier jour."""
    ends = values.groupby(values.index.to_period(frequency)).last()
    starts = ends.shift(1)
    # Pour la première période, on n'a que la valeur de départ du portefeuille.
    starts.iloc[0] = values.iloc[0]
    return ends / starts - 1


def annual_contributions(result):
    """On rapporte les gains de chaque année au capital qu'on avait en début d'année."""
    values = result.track.value
    years = values.index.year
    starts = values.groupby(years).last().shift(1, fill_value=values.iloc[0])
    # Les contributions du moteur sont exprimées en part du capital initial. On repasse en USDT.
    gains = result.contributions.groupby(years).sum() * values.iloc[0]
    return gains.div(starts, axis=0), starts


def crossed_comparison():
    """On croise deux signaux et deux pondérations pour isoler l'effet de chaque choix."""
    rows = []
    for period, (start, end) in PERIODS.items():
        for key in COMBINATIONS:
            config = scenario(key) | dict(start=start, end=end)
            result = run_backtest(config)
            rows.append(dict(period=period, start=start, end=end, scenario=key,
                             signal=config["signal"], weighting=config["weighting"], **result.metrics))
    return pd.DataFrame(rows)


def exclusions(reference):
    """On retire un candidat et on refait tous les classements, en gardant le même filtre BTC."""
    symbols = pd.read_csv(ROOT / "donnees" / "universe.csv").set_index("coin_id").symbol
    rows = []
    for coin in ALL_COINS:
        config = scenario("vol_filtre")
        config["universe"].remove(coin)
        result = run_backtest(config)
        delta = result.metrics["annual_return"] - reference.metrics["annual_return"]
        rows.append(dict(excluded=symbols[coin], coin_id=coin, delta_annual=delta, **result.metrics))
    return pd.DataFrame(rows).sort_values("delta_annual")


def comparison(results):
    rows = {}
    for key, result in results.items():
        track = result.track
        # On mesure la concentration seulement quand on est investi.
        # Avec cinq lignes à 20 %, on retrouve bien cinq actifs effectifs.
        targets = result.targets.drop(columns="USDT", errors="ignore")
        invested = targets.loc[targets.sum(axis=1) > 0]
        # Si la moitié du capital est en BTC et l'autre en réserve, on a un seul actif risqué.
        relative = invested.div(invested.sum(axis=1), axis=0)
        effective = 1 / relative.pow(2).sum(axis=1)
        rows[key] = result.metrics | dict(final=track.base_100.iloc[-1],
                                          fees_usdt=track.fees.sum(), exposure=result.exposure,
                                          effective_n=effective.mean())
    return pd.DataFrame(rows).T.rename_axis("scenario")


def robustness(initial_coins):
    """On fait varier un seul paramètre à la fois et on garde la même date de fin."""
    rows = []
    cases = {
        "depart_2020": {}, "depart_2022": {"start": "2022-01-01"},
        "depart_2024": {"start": "2024-01-01"}, "depart_2026": {"start": START},
        "univers_initial": {"universe": initial_coins},
        "sans_frais": {"fee_bps": 0}, "frais_25_pb": {"fee_bps": 25},
    }
    for case, changes in cases.items():
        for key in ["vol_long", "vol_filtre", "btc", "btc_filtre"]:
            if key.startswith("btc") and not case.startswith("depart"):
                continue
            result = run_backtest(scenario(key) | changes)
            rows.append(dict(test=case, scenario=key, **result.metrics))
    for window in (100, 300):
        result = run_backtest(scenario("vol_filtre") | {"trend_days": window})
        rows.append(dict(test=f"filtre_{window}j", scenario="vol_filtre", **result.metrics))
    return pd.DataFrame(rows)


def constant_share(config, always, share, dates):
    """On remet l'exposition à sa cible fixe aux mêmes dates que la règle testée."""
    params = Config(**config)
    prices = pd.read_csv(params.folder / "prices.csv", index_col="date", parse_dates=True)
    market = prices.loc[params.start:params.end, always.targets.columns].assign(USDT=1.0)
    # Entre deux classements, les deux portefeuilles reprennent les mêmes poids relatifs.
    basket = always.targets.reindex(dates, method="ffill")
    targets = (basket * share).assign(USDT=1 - share)
    return simulate(market, dict(targets.iterrows()), params)[0]


def timing(track, fixed):
    """On compare les rendements nets du même jour. Les écarts voisins peuvent être liés."""
    gap = (track.value.pct_change(fill_method=None) - fixed.value.pct_change(fill_method=None)).iloc[1:]
    # Newey-West sur une semaine, avec des poids décroissants de 7/8 à 1/8.
    centered = (gap - gap.mean()).to_numpy()
    variance = centered @ centered
    for lag in range(1, min(8, len(gap))):
        variance += 2 * (1 - lag / 8) * (centered[lag:] @ centered[:-lag])
    se = np.sqrt(max(0, variance)) / len(gap)
    return {"timing_annual": 365 * gap.mean(), "timing_t": gap.mean() / se if se > 1e-12 else np.nan}


def gross_return(track):
    # Avant l'ordre du soir, la valeur vaut le capital net augmenté des frais de cet ordre.
    growth = (track.value + track.fees) / track.value.shift()
    return growth.iloc[1:].prod() ** (365 / (len(track) - 1)) - 1


def exposure_rows(task):
    """On teste toutes les règles sur un portefeuille et une période."""
    period, basket = task
    start, end = RULE_PERIODS[period]
    base = scenario(basket) | dict(start=start, end=end)
    always = run_backtest(base)
    rows = []
    for rule in ("", *EXPOSURES):
        config = base | {"exposure": rule}
        result = run_backtest(config) if rule else always
        years = (len(result.track) - 1) / 365
        row = dict(period=period, start=start, end=end, basket=basket, exposure_rule=rule or "none",
                   **result.metrics, gross_annual=gross_return(result.track), exposure=result.exposure,
                   turnover=(result.track.traded / (result.track.value + result.track.fees)).sum() / years)
        if rule:
            fixed = constant_share(base, always, result.exposure, result.targets.index)
            metrics = performance(fixed.value, base["risk_free"])
            row.update(timing(result.track, fixed))
            for name in ("annual_return", "sharpe", "max_drawdown"):
                row["constant_" + name] = metrics[name]
        if rule == "mvrv_trend":
            # On laisse un jour de plus pour la publication de la donnée.
            delayed = run_backtest(config | {"mvrv_lag": 2})
            for name in ("annual_return", "total_return", "sharpe", "max_drawdown"):
                row["lag2_" + name] = delayed.metrics[name]
        rows.append(row)
    return rows


def exposure_comparison():
    """Les calculs sont indépendants. On les répartit entre quatre processus."""
    tasks = [(period, basket) for period in RULE_PERIODS for basket in BASKETS]
    with ProcessPoolExecutor(4) as pool:
        return pd.DataFrame(sum(pool.map(exposure_rows, tasks), []))


def trial_comparison():
    """On garde les onze essais, le BTC témoin et le contrôle sur le dernier vendredi."""
    rows = []
    for period, (start, end) in RULE_PERIODS.items():
        for key in ("btc", *TRIALS, *CONTROL):
            result = run_backtest(scenario(key) | dict(start=start, end=end))
            rows.append(dict(period=period, start=start, end=end, scenario=key,
                             **result.metrics, gross_annual=gross_return(result.track),
                             exposure=result.exposure, fees=result.track.fees.sum()))
    return pd.DataFrame(rows)


def write_study(folder):
    """On enregistre les tableaux utilisés dans l'application et le rapport."""
    folder.mkdir(parents=True, exist_ok=True)
    long = {k: run_backtest(scenario(k)) for k in LONG}
    short = {k: run_backtest(scenario(k)) for k in CLASSIC}
    short["btc"] = run_backtest(scenario("btc") | dict(start=START, fee_bps=0))
    # On refait le test avec les seuls actifs disponibles au départ.
    initial = long["panier"].targets.iloc[0]
    assets = pd.read_csv(ROOT / "donnees" / "universe.csv")
    fixed = assets.loc[assets.symbol.isin(initial[initial > 0].index), "coin_id"].tolist()
    comparison(long).to_csv(folder / "long_terme.csv")
    comparison(short).to_csv(folder / "comparaison.csv")
    crossed_comparison().to_csv(folder / "croisement.csv", index=False)
    exposure_comparison().to_csv(folder / "exposition.csv", index=False)
    trial_comparison().to_csv(folder / "essai_regles.csv", index=False)
    exclusions(long["vol_filtre"]).to_csv(folder / "exclusions.csv", index=False)
    short["marche"].contributions.sum().rename("contribution").to_csv(
        folder / "attribution_2026.csv", index_label="actif")
    gains, _ = annual_contributions(long["vol_filtre"])
    gains.to_csv(folder / "contributions_annuelles.csv", index_label="annee")
    values = pd.DataFrame({key: res.track.value for key, res in long.items()})
    period_returns(values, "Y").to_csv(folder / "annees.csv", index_label="annee")
    # Deux fenêtres voisines ont 364 rendements en commun.
    rolling = values.pct_change(365, fill_method=None).dropna()
    stats = pd.DataFrame({"positive": (rolling > 0).mean(),
                          "above_btc": rolling.gt(rolling.btc, axis=0).mean(),
                          "median": rolling.median(), "worst": rolling.min()})
    stats.to_csv(folder / "glissant_365j.csv", index_label="scenario")
    robustness(fixed).to_csv(folder / "robustesse.csv", index=False)
