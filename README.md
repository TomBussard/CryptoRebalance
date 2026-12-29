# CryptoRebalance

**An object-oriented Python engine for building and backtesting long-only crypto portfolios.** A `Strategy` combines a signal that picks assets, a rule that sizes each position and an optional rule that decides how much to invest. The same engine runs a capped market index, a momentum portfolio or a low-volatility basket with a Bitcoin trend filter.

I built this with **Daphné Lotterie and Clement Calviac** at Université Paris Dauphine – PSL. The [Python example](example.py) and the Flask dashboard use the same backtester.

[Strategy comparison](#four-strategies-from-two-decisions) · [Object model](#object-oriented-design) · [Portfolio maths](#from-prices-to-weights) · [Run locally](#run-locally)

## Four strategies from two decisions

**Does asset selection matter more than position sizing?** Each month we select five assets from a universe of 18. Momentum picks the five highest 30-day returns. Low volatility picks the five smallest standard deviations of daily returns over the same window. We give each holding 20% or size it in inverse proportion to its volatility.

For each asset $i$ in the selected basket $S$, let $\sigma_i$ denote its daily volatility. The two sizing rules are

```math
w_i^{\mathrm{equal}} = \frac{1}{5}
\qquad\qquad
w_i^{\mathrm{inv}} = \frac{1/\sigma_i}{\sum_{j\in S}1/\sigma_j}
```

On **1 July 2026**, TRX was the only asset both signals selected. Its own volatility was identical in the two calculations. Its inverse-volatility weight was **45.11%** alongside the momentum picks and **32.43%** in the low-volatility basket. The other four holdings changed the denominator.

![The July rebalance. TRX, SOL, PENDLE, UNI and AAVE for momentum. TRX, BTC, BNB, LTC and ETC for low volatility. The dashed line marks a 20% equal weight.](figures/target-weights.png)

All four portfolios start with 100 USDT on 1 January 2020, rebalance monthly and end on 20 December 2026. Each trade costs 10 basis points per side.

```python
from crypto_backtest import run_backtest
from crypto_backtest.sample import scenario

base = scenario("mom_long")
for signal in ("momentum", "low_vol"):
    for weighting in ("equal", "inverse_vol"):
        result = run_backtest(base | {"signal": signal, "weighting": weighting})
        print(signal, weighting, round(result.metrics["sharpe"], 3))
```

| Selection | Weights | Annualised return | Annualised volatility | Sharpe | Max drawdown |
| --- | --- | ---: | ---: | ---: | ---: |
| Momentum | Equal | 33.89% | 82.37% | 0.773 | −84.14% |
| Momentum | Inverse volatility | 41.72% | 79.44% | 0.843 | −81.29% |
| Low volatility | Equal | 55.37% | 69.42% | 0.987 | −78.24% |
| Low volatility | Inverse volatility | 63.38% | 68.42% | 1.064 | −76.91% |

![Daily portfolio values on the same log scale, with one panel per selection signal and one line per weighting rule](figures/strategy-comparison.png)

In this sample, **selection made the larger difference**. Switching from momentum to low volatility raised the Sharpe ratio by about 0.21 with equal weights and 0.22 with inverse-volatility weights. Changing the weighting rule moved it by 0.07 to 0.08.

The ranking depends on the dates. Restarting on **1 January 2026** and keeping equal weights puts momentum ahead at **−0.767** versus **−1.206** for low volatility. Both portfolios lost money. The universe also excludes delisted assets, which introduces survivorship bias.

[All four strategies over five periods](resultats/croisement.csv) · [Leave one asset out](resultats/exclusions.csv) · [Sensitivity checks](resultats/robustesse.csv)

## Object-oriented design

We use **composition** to assemble the four portfolios above from two signal classes and two weighting classes. Both signals implement the same `scores()` method, so [`Strategy.target()`](crypto_backtest/strategies.py) can use either one. It ranks the assets, passes the selected names to the weighting rule and applies any constraints. The [engine](crypto_backtest/engine.py) then applies the exposure decision and simulates the trades.

| Object | Question it answers | Implementations |
| --- | --- | --- |
| [`Signal.scores()`](crypto_backtest/strategies.py) | How should we rank eligible assets? | `SizeSignal`, `MomentumSignal`, `LowVolSignal` |
| [`Weighting.weights()`](crypto_backtest/strategies.py) | How much does each selected asset receive? | `CapWeight`, `EqualWeight`, `InverseVolWeight` |
| [`MaxWeight.apply()`](crypto_backtest/strategies.py) | How do we redistribute any amount above the cap? | Repeated proportional redistribution |
| [`Exposure.allocate()`](crypto_backtest/exposure.py) | How much of the portfolio stays in crypto? | Bitcoin trend, MVRV and calendar rules |

The [data source](crypto_backtest/data.py) supplies prices and fundamentals. The engine tracks quantities between rebalances, so weights drift as prices move. Its `BacktestResult` exposes the rankings, target weights, actual weights, signed orders, contributions, daily values and performance metrics.

### Adding a reversal strategy

Momentum buys the five strongest performers. To buy the five weakest instead, we use **inheritance**. The new class keeps the lookback from `MomentumSignal` and overrides only `scores()`. The decorator makes this class available to `Strategy` in the current Python process.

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

On 1 July this selects **ADA, AVAX, BCH, LDO and XLM**, each at 20%. Negating a score reverses the order while all positions stay long. The [extension tests](tests/test_engine.py) exercise custom signals, weights and constraints.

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

We tested the project with 64-bit Python 3.12. On Windows, double-click [LANCER.cmd](LANCER.cmd) to create the environment, install dependencies and open the dashboard. For a manual setup, create a virtual environment in the repository root with `python -m venv .venv`. Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux.

```bash
python -m pip install -r requirements.txt
python app.py --ouvrir
```

The console prints the local address. Press Ctrl+C to stop the server. After installation, the bundled data supports all of the following offline commands.

| Command | Output |
| --- | --- |
| `python example.py` | Run the four strategies, show the July allocations and compare drawdowns with and without the BTC filter. |
| `python -m crypto_backtest --scenario marche` | Reproduce the capped market index under `exports/marche/`. |
| `python -m crypto_backtest` | Run all 34 [scenarios](crypto_backtest/sample.py) and write their CSV files. |
| `python -m crypto_backtest --study` | Rebuild 11 study tables in `exports/etude/`. |
| `python -m pytest -q` | Run the offline tests for data access, accounting, strategies and the web application. |

Open **Comparaison** in the dashboard. Read across a row to change the weighting rule or down a column to change the signal. Click any cell to open its backtest and inspect individual rebalances. Select **2026 seule** to see how the ranking changes.

To rebuild the figures, install Matplotlib with `python -m pip install matplotlib` and run `python example.py --figures`. The optional `--fees` flag adds a [cost sensitivity check](figures/trading-costs.png) for two exposure rules.

The original dashboard, [technical report](Documentation.pdf), [two-page summary](resultats/Bilan.pdf) and [full guide](GUIDE.fr.md) are in French.

## Data and limits

The [local snapshot](donnees/) contains Binance spot closes in USDT, CoinGecko asset identifiers, categories and historical capitalisations, and a BTC market-value-to-realised-value series from Coin Metrics for the additional exposure rules. Price history starts in August 2017. Each asset normally needs 31 consecutive closes to enter a ranking. The market cap archive starts on 23 December 2025, so the index examples use 2026. A missing historical capitalisation raises an error.

The 18 candidates were still listed on 22 December 2026. Delisted assets are missing and earlier category membership is unknown. This creates survivorship bias. The simulations assume execution at the close, fractional holdings and a stable USDT value. The opening portfolio is already funded and the final holdings are marked to market. Slippage, market impact and interest on the reserve are excluded.

[Data collection](crypto_backtest/collect.py) · [Price checks](resultats/controle_archives.csv) · [Full configuration reference in French](GUIDE.fr.md)
