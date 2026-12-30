# CryptoRebalance

[![Tests](https://github.com/TomBussard/CryptoRebalance/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/TomBussard/CryptoRebalance/actions/workflows/tests.yml)

**An object-oriented Python backtesting engine with 34 scenarios across a universe of 18 crypto assets.** A `Strategy` object combines rules for asset selection, position sizing and market exposure. Changing those rules lets us build a capped market index, pick DeFi tokens by momentum or rotate between Bitcoin, altcoins and USDT.

I built this project with **Daphné Lotterie and Clement Calviac** at Université Paris Dauphine – PSL. The Python API and the local Flask dashboard share the same portfolio and trading logic.

[Browse the 34 scenarios](#the-34-scenarios) · [Object model](#object-oriented-design) · [Dashboard](#inside-the-dashboard) · [Portfolio maths](#from-prices-to-weights) · [Run locally](#run-locally)

## The 34 scenarios

A scenario specifies the assets, investment rules, dates and trading assumptions. The [catalogue](crypto_backtest/sample.py) includes benchmarks, variations on the same strategy and a calendar control. This lets us isolate the effect of changing one decision.

| Family | Count | What we test |
| --- | ---: | --- |
| Indices and portfolio construction | 8 | Market and Layer 1 indices with different caps and weights, 30-day momentum, low volatility and DeFi momentum. |
| Long-term comparisons | 8 | Bitcoin, an equal-weight basket, momentum and low volatility, each with and without a 200-day Bitcoin trend filter. |
| Alternative weights | 2 | Inverse-volatility weights for momentum and equal weights for low volatility. |
| Dynamic exposure | 4 | Keep the low-volatility basket and vary exposure using Bitcoin valuation, month of the year, turn of the month or day of the week. |
| Trading experiments | 11 | Weekday and weekend rules, Bitcoin/altcoin rotation, seasonal patterns, the fourth Friday, Fed meetings, a blend of seven calendar rules and two Bitcoin valuation signals. |
| Calendar control | 1 | Replace the fourth Friday with the last Friday to see whether months with five Fridays change the result. |

<details>
<summary>All 34 scenario names for the Python API and command line</summary>

Use a name with `scenario("defi")` in Python or `python -m crypto_backtest --scenario defi` in a terminal.

| Group in `sample.py` | Scenario names |
| --- | --- |
| `CLASSIC` | `marche`, `marche_libre`, `marche_egal`, `layer1`, `egal`, `momentum`, `faible_vol`, `defi` |
| `LONG` | `btc`, `btc_filtre`, `panier`, `panier_filtre`, `mom_long`, `mom_filtre`, `vol_long`, `vol_filtre` |
| `CROSSED` | `mom_inverse`, `vol_egal` |
| `EXPOSED` | `vol_mvrv`, `vol_saison`, `vol_fin_mois`, `vol_semaine` |
| `TRIALS` | `cal_semaine`, `cal_semaine_mom`, `cal_weekend`, `cal_rotation`, `cal_fin_mois`, `cal_saison`, `cal_expiration`, `cal_fomc`, `cal_mix`, `mvrv_ema`, `mvrv_zscore` |
| `CONTROL` | `cal_dernier` |

The eight `CLASSIC` scenarios start in January 2026 with zero fees. The other 26 start in January 2020 with 10 basis points per purchase or sale. All end on 20 December 2026. Match periods and costs before comparing performance across groups.

</details>

### How much capital stays invested?

Two strategies can both trade only Bitcoin and still take very different risks. In 2022 the monthly trend filter kept the portfolio **entirely in USDT**. The MVRV strategy invested **27.7%** on average. In 2023 that share rose to **97.7%**. The rule uses a rolling z-score of Bitcoin’s market value relative to its realised value (MVRV).

![Average share invested in crypto for nine scenarios from 2020 to 2026. The Bitcoin trend filter and MVRV z-score behave differently, while weekly rotation stays close to 62%.](figures/strategy-exposure.png)

<details>
<summary>Reproduce the nine rows from daily holdings</summary>

```python
import pandas as pd
from crypto_backtest import run_backtest
from crypto_backtest.sample import scenario

names = ["btc", "btc_filtre", "mvrv_zscore", "vol_mvrv", "vol_semaine",
         "vol_fin_mois", "cal_rotation", "cal_mix", "cal_fomc"]
rows = {}
for name in names:
    weights = run_backtest(scenario(name)).weights.iloc[:-1]
    invested = weights.drop(columns="USDT", errors="ignore").sum(axis=1)
    rows[name] = invested.groupby(invested.index.year).mean()

print((100 * pd.DataFrame(rows).T).round(1))
```

We use the weights held after each close. The final close has no subsequent return in the sample, so we exclude it. Each cell gives the average percentage of capital held in crypto for that year.

</details>

[Long-term results](resultats/long_terme.csv) · [Exposure rules](resultats/exposition.csv) · [Calendar and MVRV experiments](resultats/essai_regles.csv)

## Object-oriented design

We use **composition** to build portfolios from interchangeable rules. For example, the market index combines `SizeSignal`, `CapWeight` and a 30% cap on each of eight assets. The DeFi portfolio uses `MomentumSignal`, `InverseVolWeight` and a 45% cap on each of three tokens.

Both signals implement `scores()`. [`Strategy.target()`](crypto_backtest/strategies.py) can therefore rank the eligible assets, size the selected positions and apply the constraints in exactly the same way for either portfolio. The [engine](crypto_backtest/engine.py) then applies the exposure rule and executes the orders.

| Object | Question it answers | Implementations |
| --- | --- | --- |
| [`Signal.scores()`](crypto_backtest/strategies.py) | How should we rank eligible assets? | `SizeSignal`, `MomentumSignal`, `LowVolSignal` |
| [`Weighting.weights()`](crypto_backtest/strategies.py) | How much does each selected asset receive? | `CapWeight`, `EqualWeight`, `InverseVolWeight` |
| [`MaxWeight.apply()`](crypto_backtest/strategies.py) | How do we redistribute any amount above the cap? | Repeated proportional redistribution |
| [`Exposure.allocate()`](crypto_backtest/exposure.py) | How much of the portfolio stays in crypto? | Bitcoin trend, MVRV and calendar rules |

The [data source](crypto_backtest/data.py) supplies prices and fundamentals. The engine tracks quantities between rebalances, so weights drift as prices move. Its `BacktestResult` exposes the rankings, target weights, actual weights, signed orders, contributions, daily values and performance metrics.

### Extending the engine

The standard momentum scenario buys the five strongest performers. To buy the five weakest instead, we use **inheritance**. The new class keeps the lookback from `MomentumSignal` and overrides only `scores()`. The decorator makes this class available to `Strategy` in the current Python process.

```python
from crypto_backtest import run_backtest
from crypto_backtest.sample import scenario
from crypto_backtest.strategies import MomentumSignal, register_signal

@register_signal("reversal")
class Reversal(MomentumSignal):
    def scores(self, prices, caps):
        return -super().scores(prices, caps)

result = run_backtest(scenario("mom_long") | {"signal": "reversal"})
weights = result.targets.loc["2026-07-01"]
print(weights[weights > 0])
```

On 1 July 2026 this selects **ADA, AVAX, BCH, LDO and XLM**, each at 20%. Negating a score reverses the order while all positions stay long. The [extension tests](tests/test_engine.py) exercise custom signals, weights and constraints.

## Inside the dashboard

The Flask app is in French. **Backtest** starts from nine portfolio presets and lets you change the signal, weighting, exposure and benchmark. **Essais** opens the eleven experimental rules alongside Bitcoin and the last-Friday control. Click a screenshot to enlarge it.

| Backtest · Bitcoin trend filter | Essais · Calendar and valuation rules |
| --- | --- |
| [![Dashboard comparing a filtered low-volatility portfolio with Bitcoin, including the value chart, holdings and monthly returns.](figures/dashboard.jpg)](figures/dashboard.jpg) | [![Eleven experimental strategies, the Bitcoin benchmark and the last-Friday calendar control.](figures/trials.jpg)](figures/trials.jpg) |

Open **Étude** to trace the trades behind a rebalance. In **Comparaison**, each cell opens the simulation behind the reported Sharpe ratio.

## Worked example with four portfolios

**Does asset selection matter more than position sizing?** This example uses four of the 34 scenarios. We combine two 30-day signals with two weighting rules. Momentum picks the five highest returns and low volatility picks the five smallest standard deviations of daily returns.

For each asset $i$ in the selected basket $S$, let $\sigma_i$ denote its daily volatility. We can split the capital equally or give more weight to assets with lower volatility.

```math
w_i^{\mathrm{equal}} = \frac{1}{5}
\qquad\qquad
w_i^{\mathrm{inv}} = \frac{1/\sigma_i}{\sum_{j\in S}1/\sigma_j}
```

On **1 July 2026**, TRX was the only asset both signals selected. Its own volatility was identical in the two calculations. Its inverse-volatility weight was **45.11%** alongside the momentum picks and **32.43%** in the low-volatility basket. The other four holdings changed the denominator.

![The July rebalance. TRX, SOL, PENDLE, UNI and AAVE for momentum. TRX, BTC, BNB, LTC and ETC for low volatility. The dashed line marks a 20% equal weight.](figures/target-weights.png)

The [Python example](example.py) starts each portfolio with 100 USDT on 1 January 2020 and rebalances monthly through 20 December 2026. Each trade costs 10 basis points per side.

| Selection | Weights | Annualised return | Annualised volatility | Sharpe | Max drawdown |
| --- | --- | ---: | ---: | ---: | ---: |
| Momentum | Equal | 33.89% | 82.37% | 0.773 | −84.14% |
| Momentum | Inverse volatility | 41.72% | 79.44% | 0.843 | −81.29% |
| Low volatility | Equal | 55.37% | 69.42% | 0.987 | −78.24% |
| Low volatility | Inverse volatility | 63.38% | 68.42% | 1.064 | −76.91% |

Switching the selection signal raised the Sharpe ratio by about 0.21 to 0.22 in this sample. Changing the weighting rule moved it by 0.07 to 0.08. The ranking depends on the dates. When we restart on 1 January 2026, equal-weight momentum leads at **−0.767** versus **−1.206** for equal-weight low volatility. Both lost money.

<details>
<summary>Run these four scenarios and inspect the portfolio values</summary>

```python
from crypto_backtest import run_backtest
from crypto_backtest.sample import scenario

for name in ("mom_long", "mom_inverse", "vol_egal", "vol_long"):
    result = run_backtest(scenario(name))
    print(name, round(result.metrics["sharpe"], 3))
```

![Daily portfolio values on the same log scale, with one panel per selection signal and one line per weighting rule](figures/strategy-comparison.png)

[Five sample periods](resultats/croisement.csv) · [Leave one asset out](resultats/exclusions.csv) · [Sensitivity checks](resultats/robustesse.csv)

</details>

## From prices to weights

### Ranking the assets

For an order at the close of day $t$, we use prices through $t-1$. The last 31 consecutive closes give $L=30$ daily returns. With $P_{i,s}$ denoting the closing price of asset $i$ on day $s$, we compute

```math
r_{i,s} = \frac{P_{i,s}}{P_{i,s-1}}-1
\qquad
m_{i,t} = \frac{P_{i,t-1}}{P_{i,t-L-1}}-1
```

```math
\sigma_{i,t} = \sqrt{\frac{1}{L-1}\sum_{s=t-L}^{t-1}\left(r_{i,s}-\bar r_{i,t}\right)^2}
```

Here $\bar r_{i,t}$ is the mean of those daily returns. `MomentumSignal` scores each asset by $m_{i,t}$ and `LowVolSignal` by $-\sigma_{i,t}$. Both use the same descending sort.

For the July rebalance we use closes from 31 May through 30 June. TRX ranked fourth by momentum with a **−10.27%** return and first by low volatility with a **1.32%** daily standard deviation. In the low-volatility basket, the reciprocal of its volatility is 75.783. The five reciprocals sum to 233.715, giving TRX a weight of **32.43%**. A position bought at the 1 July close first earns the return from 1 to 2 July.

### Capping a market index

In the `marche` scenario, `SizeSignal` ranks assets by market capitalisation with a two-day publication lag. `CapWeight` normalises the capitalisations of the eight largest eligible assets into weights $b_i$. With $N$ assets, a cap $c$ is feasible only if $Nc \geq 1$. `MaxWeight` redistributes the excess proportionally. The multiplier $\lambda$ scales the uncapped positions so the weights sum to one.

```math
w_i = \min(c,\lambda b_i)
\qquad
\sum_{i=1}^{N} w_i = 1.
```

On 1 July, LINK took eighth place ahead of ADA using 29 June data. The uncapped weight of BTC is **74.24%** and ETH's is **11.91%**. After capping BTC at 30%, redistributing its excess would push ETH above the same limit. Both finish at **30%** and the other six assets share the remaining 40%. The cap applies at rebalancing. Prices can move the weights beyond it between decisions.

### Deciding when to invest

The `vol_filtre` scenario keeps the low-volatility picks and their inverse-volatility weights. At each monthly decision `BtcTrend` compares the previous Bitcoin close with its 200-day moving average. The portfolio invests a fraction $a_t$ in the basket and holds $1-a_t$ in USDT.

```math
a_t = \mathbf{1}\left\{P_{\mathrm{BTC},t-1} >
\frac{1}{200}\sum_{k=1}^{200}P_{\mathrm{BTC},t-k}\right\}
```

On 1 July, Bitcoin's previous close was **58,624.71 USDT**, below its **75,399.20 USDT** average. The filter kept the portfolio entirely in USDT until the August decision. The engine still recorded the ranking.

![Daily drawdowns of the same low-volatility basket with and without the Bitcoin trend filter](figures/drawdowns.png)

Over the full period, the filter reduced maximum drawdown from **76.91% to 60.35%**. Annualised return fell from **63.38% to 62.52%** and annualised volatility from **68.42% to 54.77%**. The portfolio held crypto for 1,489 of 2,545 daily return intervals.

### Measuring performance

For daily portfolio value $V_t$ after trading, let $R_t = V_t/V_{t-1}-1$. The [performance function](crypto_backtest/engine.py) uses 365 days per year. With the zero risk-free rate used here and sample standard deviation $s(R)$, the reported measures are

```math
\mathrm{Sharpe} = \sqrt{365}\,\frac{\bar R}{s(R)}
\qquad
\mathrm{MaxDD} = \min_t\left(\frac{V_t}{\max_{u\leq t}V_u}-1\right).
```

Annualised return is the geometric growth rate $(V_T/V_0)^{365/T}-1$ over $T$ daily intervals. The Sharpe ratio uses the arithmetic mean of daily returns, which explains why dividing the annualised return column by the volatility column gives a different number.

## Run locally

[GitHub Actions](https://github.com/TomBussard/CryptoRebalance/actions/workflows/tests.yml) runs the full test suite on Ubuntu with Python 3.12 for each push to `main` and each pull request targeting `main`. The tests use the bundled data and require no exchange credentials.

We tested the project with 64-bit Python 3.12. On Windows, double-click [LANCER.cmd](LANCER.cmd) to create the environment, install dependencies and open the dashboard. For a manual setup, create a virtual environment in the repository root with `python -m venv .venv`. Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux.

```bash
python -m pip install -r requirements.txt
python app.py --ouvrir
```

The console prints the local address. Press Ctrl+C to stop the server. After installation, the bundled data supports all of the following offline commands.

| Command | Output |
| --- | --- |
| `python -m crypto_backtest` | Run all 34 scenarios and write the results to `exports/`, with one row per scenario in `exports/comparaison.csv`. |
| `python -m crypto_backtest --scenario marche` | Reproduce the capped market index under `exports/marche/`. |
| `python -m crypto_backtest --scenario cal_rotation` | Run the Bitcoin/altcoin rotation and inspect its daily weights and trades. |
| `python example.py` | Reproduce the four-portfolio example and compare drawdowns with and without the Bitcoin filter. |
| `python -m crypto_backtest --study` | Rebuild 11 study tables in `exports/etude/`. |
| `python -m pytest -q` | Run the offline tests for data access, accounting, strategies and the web application. |

To rebuild the four-portfolio and drawdown figures, install Matplotlib with `python -m pip install matplotlib` and run `python example.py --figures`. The optional `--fees` flag adds a [cost sensitivity check](figures/trading-costs.png) for two exposure rules.

The original dashboard, [technical report](Documentation.pdf), [two-page summary](resultats/Bilan.pdf) and [full guide](GUIDE.fr.md) are in French.

## Data and limits

The [local snapshot](donnees/) contains Binance spot closes in USDT, CoinGecko asset identifiers, categories and historical capitalisations, and a BTC market-value-to-realised-value series from Coin Metrics for the additional exposure rules. Price history starts in August 2017. Each asset normally needs 31 consecutive closes to enter a ranking. The market cap archive starts on 23 December 2025, so the index examples use 2026. A missing historical capitalisation raises an error.

The 18 candidates were still listed on 22 December 2026. Delisted assets are missing and earlier category membership is unknown. This creates survivorship bias. The simulations assume execution at the close, fractional holdings and a stable USDT value. The opening portfolio is already funded and the final holdings are marked to market. Slippage, market impact and interest on the reserve are excluded.

[Data collection](crypto_backtest/collect.py) · [Price checks](resultats/controle_archives.csv) · [Full configuration reference in French](GUIDE.fr.md)
