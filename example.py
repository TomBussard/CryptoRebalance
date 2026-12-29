"""Reproduce the two comparisons in the project overview using the local CSV files."""

import argparse
from pathlib import Path

import pandas as pd

from crypto_backtest import run_backtest
from crypto_backtest.sample import scenario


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


def draw_figures(returns, drawdowns):
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    folder = Path(__file__).parent / "figures"
    folder.mkdir(exist_ok=True)
    ink, teal, copper = "#103c46", "#1c7785", "#b4673f"

    def axes(title, ylabel):
        fig, ax = plt.subplots(figsize=(8, 3.7), layout="constrained")
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_title(title, color=ink, weight="bold", pad=12)
        ax.set_ylabel(ylabel, color=ink)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        return fig, ax

    fig, ax = axes("When do trading costs change the ranking?", "Annualised return")
    ax.plot(returns.index, returns.vol_filtre, "o-", color=teal, label="Low volatility with BTC filter")
    ax.plot(returns.index, returns.cal_rotation, "o-", color=copper, label="Day-of-week rotation")
    ax.set_xticks(returns.index)
    ax.set_xlabel("Fee per purchase or sale (basis points)", color=ink)
    ax.legend(loc="upper right", frameon=False, labelcolor=ink)
    fig.savefig(folder / "trading-costs.png", dpi=180)
    plt.close(fig)

    fig, ax = axes("Drawdowns of the same low-volatility basket", "Decline from previous peak")
    ax.plot(drawdowns.index, drawdowns.vol_long, color=copper, lw=1.2, label="Always invested")
    ax.plot(drawdowns.index, drawdowns.vol_filtre, color=teal, lw=1.2, label="With BTC filter")
    ax.set_ylim(-0.88, 0.02)
    ax.set_xlim(drawdowns.index[0], drawdowns.index[-1])
    ax.legend(loc="lower left", frameon=False, labelcolor=ink)
    fig.savefig(folder / "drawdowns.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figures", action="store_true", help="Plot all 16 fee levels with Matplotlib.")
    args = parser.parse_args()
    returns = compare_fees(range(16) if args.figures else [0, 5, 6, 10])
    print("Annualised returns by fee (basis points)")
    print(returns.to_string(float_format="{:.2%}".format))

    drawdowns = {}
    for key in ("vol_long", "vol_filtre"):
        result = run_backtest(scenario(key))
        drawdowns[key] = result.track.drawdown
        print(f"{key} maximum drawdown {result.metrics['max_drawdown']:.2%}")
    if args.figures:
        draw_figures(returns, pd.DataFrame(drawdowns))


if __name__ == "__main__":
    main()
