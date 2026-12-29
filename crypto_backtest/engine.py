"""On suit les positions jour par jour, puis on calcule la performance du portefeuille."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .config import Config
from .data import DAY, ApiDataSource, CsvDataSource, read_mvrv
from .errors import ConfigError, DataError
from .strategies import Strategy


def performance(values, risk_free=0):
    """On compte 365 jours par an puisque les cryptos cotent aussi le week-end."""
    returns = values.pct_change(fill_method=None).dropna()
    growth = values.iloc[-1] / values.iloc[0]
    # Pour le Sharpe, on compare les rendements et le taux sans risque sur une journée.
    daily_rate = (1 + risk_free) ** (1 / 365) - 1
    std = returns.std(ddof=1)
    sharpe = np.nan
    # Quand la valeur du portefeuille reste fixe, le Sharpe n'est pas défini.
    if std > 1e-12:
        sharpe = (returns.mean() - daily_rate) / std * np.sqrt(365)
    metrics = {
        "total_return": growth - 1,
        "annual_return": growth ** (365 / len(returns)) - 1,
        "volatility": std * np.sqrt(365),
        "sharpe": sharpe,
        "max_drawdown": (values / values.cummax() - 1).min(),
    }
    return {name: float(value) for name, value in metrics.items()}


@dataclass
class BacktestResult:
    track: pd.DataFrame
    targets: pd.DataFrame
    weights: pd.DataFrame
    metrics: dict
    scores: pd.DataFrame
    contributions: pd.DataFrame
    orders: pd.DataFrame

    @property
    def exposure(self):
        # La dernière position ne porte aucun rendement dans la période.
        if "USDT" not in self.weights:
            return 1.0
        return float(1 - self.weights.USDT.iloc[:-1].mean())

    def __str__(self):
        start, end = self.track.index[[0, -1]]
        return (f"{start.date()} au {end.date()} | Base 100 : {self.track.base_100.iloc[-1]:.2f}"
                f" | Rendement : {self.metrics['total_return']:.2%}"
                f" | Baisse maximale : {self.metrics['max_drawdown']:.2%}")

    def tables(self):
        metrics = pd.Series(self.metrics, name="value").rename_axis("metric")
        return {"track_record": self.track, "target_weights": self.targets,
                "daily_weights": self.weights, "metrics": metrics, "scores": self.scores,
                "contributions": self.contributions, "orders": self.orders}

    def export(self, folder):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for name, table in self.tables().items():
            table.to_csv(folder / f"{name}.csv")


def rebalance_dates(config):
    if config.frequency == "monthly":
        first_days = pd.date_range(config.start, config.end, freq="MS")
        # Si on démarre en milieu de mois, on investit tout de suite.
        return {config.start, *first_days}
    step = "7D" if config.frequency == "weekly" else "D"
    return set(pd.date_range(config.start, config.end, freq=step))


def decide(day, prices, caps, strategy):
    # On s'arrête à la veille. Le cours de ce soir sert à passer les ordres.
    history = prices.loc[day - strategy.history * DAY:day - DAY].dropna(axis=1)
    needed = 1 if strategy.config.n == "all" else strategy.config.n
    if len(history.columns) < needed:
        raise DataError(f"{day.date()} : nombre d'actifs admissibles insuffisant "
                        f"({len(history.columns)} sur {needed}). Vérifiez la période et l'historique.")
    known_caps = None
    if strategy.needs_caps:
        # On laisse une journée de marge à CoinGecko pour publier les capitalisations.
        date = day - 2 * DAY
        if date not in caps.index:
            raise DataError(f"Capitalisations absentes le {date.date()} (limite de 365 jours).")
        known_caps = caps.loc[date, history.columns]
        invalid = (known_caps <= 0) | ~np.isfinite(known_caps)
        if invalid.any():
            names = ", ".join(known_caps.index[invalid])
            raise DataError(f"Capitalisations invalides le {date.date()} : {names}.")
    return strategy.target(history, known_caps)


def trade_cost(positions, target, wealth, fee_bps):
    """On paie des frais à l'achat et à la vente, uniquement sur les cryptos échangées."""
    rate = fee_bps / 10_000
    fee = 0.0
    # Plus on paie de frais, moins on peut acheter. On recalcule les deux jusqu'à stabilisation.
    for _ in range(10):
        traded = np.abs((wealth - fee) * target - positions).sum()
        new_fee = traded * rate
        if abs(new_fee - fee) <= 1e-12 * wealth:
            break
        fee = new_fee
    return traded, new_fee


def simulate(market, targets, params):
    """On suit les quantités détenues chaque jour et on passe les ordres aux dates prévues."""
    orders = {}
    values, daily, gains = [], [], []
    quantities = np.zeros(len(market.columns))
    positions = np.zeros(len(market.columns))
    wealth = params.initial
    # La réserve en USDT, quand il y en a une, occupe toujours la dernière colonne.
    n_assets = len(market.columns.drop("USDT", errors="ignore"))
    first = market.index[0]

    for day, close in zip(market.index, market.to_numpy()):
        previous = positions.copy()
        held = quantities > 0
        if day != first:
            # On calcule le gain du jour avec les quantités qu'on détenait hier.
            positions[held] = quantities[held] * close[held]
            wealth = positions.sum()
        gains.append(positions - previous)
        traded, fee = 0.0, 0.0
        if day in targets:
            allocation = targets[day].reindex(market.columns, fill_value=0).to_numpy()
            if not np.isfinite(allocation).all() or (allocation < 0).any() or abs(allocation.sum() - 1) > 1e-10:
                raise ConfigError(f"Allocation invalide le {day.date()}.")
            if not np.isfinite(close[allocation > 0]).all():
                raise DataError(f"Clôture absente pour une position du {day.date()}.")
            # Le premier jour, on part d'un portefeuille déjà constitué, sans frais d'entrée.
            if day != first:
                traded, fee = trade_cost(positions[:n_assets], allocation[:n_assets],
                                         wealth, params.fee_bps)
                wealth -= fee
            # On note les achats en positif et les ventes en négatif, en USDT.
            wanted = wealth * allocation
            orders[day] = (wanted - positions)[:n_assets] if day != first else np.zeros(n_assets)
            positions = wanted
            # On remet les quantités à zéro pour sortir les actifs qu'on vient de vendre.
            quantities[:] = 0
            held = positions > 0
            quantities[held] = positions[held] / close[held]
        daily.append(positions / wealth)
        values.append((wealth, traded, fee))

    track = pd.DataFrame(values, index=market.index, columns=["value", "traded", "fees"])
    track["base_100"] = track.value / params.initial * 100
    track["drawdown"] = track.value / track.value.cummax() - 1
    weights = pd.DataFrame(daily, index=market.index, columns=market.columns)
    # On divise tous les gains par le même capital pour pouvoir additionner les contributions.
    contributions = pd.DataFrame(gains, index=market.index, columns=market.columns) / params.initial
    contributions["fees"] = -track.fees / params.initial
    trades = pd.DataFrame.from_dict(orders, orient="index", columns=market.columns[:n_assets])
    return track, weights, contributions, trades.rename_axis("date")


def run_backtest(config: dict) -> BacktestResult:
    """On lance un scénario en gardant la configuration de départ intacte."""
    try:
        params = Config(**config)
        strategy = Strategy(params)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ConfigError(f"Paramètres incorrects : {exc}") from exc
    sources = {"csv": CsvDataSource, "api": ApiDataSource}
    try:
        prices, caps, btc = sources[params.source]().load(params, strategy)
    except (OverflowError, pd.errors.OutOfBoundsDatetime, pd.errors.OutOfBoundsTimedelta) as exc:
        raise ConfigError("Les dates ou la durée d'historique dépassent les limites du calendrier.") from exc
    selections = rebalance_dates(params)
    dates = selections
    market = prices.loc[params.start:].copy()
    rule = strategy.exposure
    if rule:
        if rule.needs_btc and btc.loc[params.start - rule.history * DAY:params.start - DAY].isna().any():
            raise DataError(f"La règle d'exposition demande {rule.history} clôtures BTC "
                            f"avant le {params.start.date()}.")
        mvrv = read_mvrv(params) if rule.needs_mvrv else None
        plan = rule.plan(btc, mvrv, params.mvrv_lag).loc[params.start:]
        if not np.isfinite(plan.to_numpy()).all():
            raise DataError("Une part investie manque sur la période de simulation.")
        if rule.daily:
            # On reprend la dernière sélection si seule l'exposition change.
            changes = plan.ne(plan.shift()).any(axis=1)
            dates = selections | set(plan.index[changes])
        market["USDT"] = 1.0

    targets, scores = {}, {}
    for day in sorted(dates):
        if day in selections:
            weights, ranking = decide(day, prices, caps, strategy)
        scores[day] = ranking
        targets[day] = rule.allocate(weights, plan.loc[day]) if rule else weights
    track, weights, contributions, trades = simulate(market, targets, params)
    # Le journal doit distinguer le jour du dernier classement du jour de l'ordre.
    ranking_days = track.index.to_series().where(track.index.isin(selections))
    track["selection_date"] = ranking_days.ffill()
    if rule:
        for name, values in rule.details(btc).items():
            track[name] = values
    target_frame = pd.DataFrame(targets).T.reindex(columns=market.columns).fillna(0)
    score_frame = pd.DataFrame(scores).T.reindex(columns=prices.columns)
    return BacktestResult(track, target_frame.rename_axis("date"), weights,
                          performance(track.value, params.risk_free),
                          score_frame.rename_axis("date"), contributions, trades)
