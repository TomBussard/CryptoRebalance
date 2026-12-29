"""Compare selection and weighting rules on the bundled daily prices."""

import argparse

import pandas as pd

from crypto_backtest import run_backtest
from crypto_backtest.sample import scenario


def compare_strategies():
    # Keep the universe, dates, lookback, monthly calendar and costs fixed.
    base = scenario("mom_long")
    results = {}
    for signal in ("momentum", "low_vol"):
        for weighting in ("equal", "inverse_vol"):
            config = base | {"signal": signal, "weighting": weighting}
            results[signal, weighting] = run_backtest(config)
    return results


def show_results(results, date):
    rows = []
    for (signal, weighting), result in results.items():
        m = result.metrics
        rows.append({
            "Selection": signal, "Weights": weighting,
            "CAGR": f"{m['annual_return']:.2%}", "Volatility": f"{m['volatility']:.2%}",
            "Sharpe": f"{m['sharpe']:.3f}", "Max drawdown": f"{m['max_drawdown']:.2%}",
        })
    print(pd.DataFrame(rows).to_string(index=False))

    # Each row is an asset held by at least one of the four strategies.
    targets = pd.DataFrame({key: r.targets.loc[date] for key, r in results.items()})
    print(f"\nTarget weights on {date}")
    print(targets.loc[targets.sum(axis=1) > 0].to_string(float_format="{:.2%}".format))


def compare_fees(rates):
    rows = []
    for rate in rates:
        row = {"fee_bps": rate}
        for key in ("vol_filtre", "cal_rotation"):
            config = scenario(key)
            config["fee_bps"] = rate
            row[key] = run_backtest(config).metrics["annual_return"]
        rows.append(row)
    return pd.DataFrame(rows).set_index("fee_bps")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fees", action="store_true", help="Also compare costs for two exposure rules.")
    parser.add_argument("--figures", action="store_true", help="Save the plots using Matplotlib.")
    args = parser.parse_args()

    date = "2026-07-01"
    results = compare_strategies()
    show_results(results, date)

    basket = results["low_vol", "inverse_vol"]
    filtered = run_backtest(scenario("vol_filtre"))
    print("\nMaximum drawdown of the inverse-volatility basket")
    print(f"Always invested  {basket.metrics['max_drawdown']:.2%}")
    print(f"BTC trend filter {filtered.metrics['max_drawdown']:.2%}")

    if args.fees:
        returns = compare_fees(range(16) if args.figures else [0, 5, 6, 10])
        print("\nAnnualised returns by fee (basis points)")
        print(returns.to_string(float_format="{:.2%}".format))

    if args.figures:
        from plot_examples import plot_strategies, plot_drawdowns, plot_costs

        plot_strategies(results, date)
        plot_drawdowns(basket, filtered)
        if args.fees:
            plot_costs(returns)


if __name__ == "__main__":
    main()
