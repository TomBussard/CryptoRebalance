# CryptoRebalance

CryptoRebalance is a Python backtester for long-only crypto portfolios. It lets me trace a change in an index from the ranking of its constituents to the orders at the close, then measure how much the trades cost. The local Flask dashboard and the Python API run the same calculations.

I built this project with **Daphné Lotterie and Clement Calviac** at Université Paris Dauphine – PSL. The original interface, [technical report](Documentation.pdf), [two-page summary](resultats/Bilan.pdf) and [full project guide](GUIDE.fr.md) are in French. The [Python example](example.py) reproduces the comparisons below in English.

## When trading costs change the ranking

How large a fee would it take for a slower strategy to overtake a faster one? I replayed two rules at 16 fee levels, from 0 to 15 basis points on each purchase and sale. Each simulation starts with 100 USDT on 1 January 2020 and ends on 20 December 2026.

- **Day-of-week rotation.** The portfolio takes different amounts of Bitcoin exposure from Sunday to Wednesday, holds USDT on Thursday and buys an equally weighted basket of other eligible assets on Friday and Saturday. This rule excludes ETH.
- **Low volatility with a BTC filter.** At the start of each month, we select the five assets with the lowest volatility over 30 days and weight them by inverse volatility. If the previous BTC close is at or below its 200-day moving average, the portfolio holds USDT until the next monthly decision.

![Annualised returns by fee level, with the two strategies changing places between five and six basis points](figures/trading-costs.png)

| Fee on each side | Day-of-week rotation | Low volatility with BTC filter |
| --- | ---: | ---: |
| 0 bp | 88.02% | 63.67% |
| 5 bp | 66.48% | 63.10% |
| 6 bp | 62.47% | 62.98% |
| 10 bp | 47.40% | 62.52% |

The rotation leads at **5 bp** and falls behind at **6 bp**. Changing the fee leaves each strategy's targets unchanged. The frequent switches in the rotation expose more capital to fees. The two rules also differ in their asset universe and exposure, so this comparison measures the sensitivity of these particular portfolios.

At 10 bp, the filtered basket pays **96.33 USDT** in commissions. Its closing value falls from **3,104.47** to **2,955.37 USDT**. The **149.10 USDT** gap includes the subsequent returns on the money that would otherwise have stayed in the portfolio.

[Reproduce the fee comparison](example.py) · [Inspect the rotation rule](crypto_backtest/trials.py) · [See the calendar experiments](resultats/essai_regles.csv)

## Inside a rebalance

On 1 July 2026 the market index had room for eight assets. The two candidates around the cut-off were LINK and ADA. CoinGecko's 29 June observations put LINK eighth at **$5.43 billion** and ADA ninth at **$5.35 billion**. The two-day lag leaves time for publication.

| Asset | Rank | 30 June closing weight | 1 July target | Order at the 1 July close |
| --- | ---: | ---: | ---: | ---: |
| LINK | 8 | 0.00% | 0.98% | Buy 0.60039 USDT |
| ADA | 9 | 1.00% | 0.00% | Sell 0.64201 USDT |

The engine first values the old quantities at the 1 July close. It then trades into the new allocation. LINK earns its first daily return in the index from 1 to 2 July. The demonstration uses the zero-fee market index so the orders can be checked directly against the holdings.

A **30% cap** applies when the engine sets target weights. The quantity of ETH stays fixed between monthly decisions. Its weight moved from 30% on 1 December to **32.86%** on 20 December as prices changed.

To inspect the decision, open **Étude**, choose **2026** and follow the link for LINK. The journal shows the ranking date, data cut-offs, scores, weights and signed orders.

## What the trend filter changes

For a closer comparison I kept the selection, inverse-volatility weights, monthly calendar and 10 bp fee fixed. Only the decision to hold crypto or USDT changed.

![Daily drawdowns of the same low-volatility basket with and without the Bitcoin trend filter](figures/drawdowns.png)

| 1 Jan 2020 to 20 Dec 2026 | Always invested | BTC trend filter |
| --- | ---: | ---: |
| Annualised return | 63.38% | 62.52% |
| Annualised volatility | 68.42% | 54.77% |
| Sharpe ratio at a zero risk-free rate | 1.06 | 1.16 |
| Maximum drawdown | −76.91% | −60.35% |

The filter reduced the largest peak-to-trough loss by about **16.6 percentage points** and gave up **0.86 percentage points** of annualised return. The flat stretches below the previous peak show periods in USDT. The filtered portfolio was invested over 1,489 of 2,545 daily return intervals. It missed part of the 2023 recovery.

[Compare long-run results](resultats/long_terme.csv) · [Change the start date or fees](resultats/robustesse.csv) · [Remove one asset at a time](resultats/exclusions.csv)

## Object-oriented design

A single call to `run_backtest(config)` returns a `BacktestResult`. The engine values positions, applies fees and records orders. Each strategy combines independent decisions.

| Component | Responsibility |
| --- | --- |
| [DataSource](crypto_backtest/data.py) | Load the supplied CSV files or collect public market data and read it through the same checks. |
| [Signal](crypto_backtest/strategies.py) | Rank eligible assets by market capitalisation, trailing return or low volatility. |
| [Weighting and constraints](crypto_backtest/strategies.py) | Allocate equal, market-cap or inverse-volatility weights. Redistribute any excess above the per-asset cap. |
| [Exposure](crypto_backtest/exposure.py) | Determine the share invested in risky assets. The remainder earns zero in USDT. |
| [BacktestResult](crypto_backtest/engine.py) | Export daily values, target and actual weights, metrics, scores, contributions and orders as seven CSV files. |

To change a scenario, I can replace a single key. A new signal can register its own scoring class with `@register_signal`. The [extension tests](tests/test_engine.py) add a signal, a weighting rule and a constraint without changing the engine.

```python
from crypto_backtest import run_backtest
from crypto_backtest.sample import scenario

config = scenario("vol_filtre")
for fee in (0, 10):
    result = run_backtest(config | {"fee_bps": fee})
    print(f"{fee} bp    {result.track.value.iloc[-1]:,.2f} USDT")

result.export("exports/filtered")
```

## Run locally

We tested the project with 64-bit Python 3.12. On Windows, double-click [LANCER.cmd](LANCER.cmd) to create the environment, install dependencies and open the dashboard. For a manual setup, create a virtual environment in the repository root with `python -m venv .venv`. Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS and Linux.

```bash
python -m pip install -r requirements.txt
python app.py --ouvrir
```

The console prints the local address. Press Ctrl+C to stop the server. After installation, the bundled data supports all of the following offline commands.

| Command | Output |
| --- | --- |
| `python example.py` | Compare the four fee levels in the table and both maximum drawdowns. |
| `python -m crypto_backtest --scenario marche` | Reproduce the capped market index under `exports/marche/`. |
| `python -m crypto_backtest` | Run all 34 [scenarios](crypto_backtest/sample.py) and write their CSV files. |
| `python -m crypto_backtest --study` | Rebuild 11 study tables in `exports/etude/`. |
| `python -m pytest -q` | Run the offline tests for data access, accounting, strategies and the web application. |

To regenerate both plots, install Matplotlib with `python -m pip install matplotlib` and run `python example.py --figures`.

The dashboard has nine starting portfolios. **Frais par ordre** sets the percentage fee on each buy or sale. Entering **0.10** in the percentage field is equivalent to `fee_bps=10`. Under **Comparer à**, choose **Même stratégie sans frais** to keep the portfolio rules fixed and compare both paths. The ZIP export includes the configuration and seven CSV files for each path.

## Data and limits

The [local snapshot](donnees/) contains Binance spot closes in USDT, CoinGecko asset identifiers, categories and historical capitalisations, and a BTC market-value-to-realised-value series from Coin Metrics for the additional exposure rules. Price history starts in August 2017. Each asset normally needs 31 consecutive closes to enter a ranking. The market cap archive starts on 23 December 2025, so the index examples use 2026. A missing historical capitalisation raises an error.

The 18 candidates were still listed on 22 December 2026. Delisted assets are missing and earlier category membership is unknown. This creates survivorship bias. The simulations assume execution at the close, fractional holdings and a stable USDT value. The opening portfolio is already funded and the final holdings are marked to market. Slippage, market impact and interest on the reserve are excluded.

[Data collection](crypto_backtest/collect.py) · [Price checks](resultats/controle_archives.csv) · [Full configuration reference in French](GUIDE.fr.md)
