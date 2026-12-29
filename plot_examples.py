"""Optional figures for the examples in the README."""

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import PercentFormatter, StrMethodFormatter

FOLDER = Path(__file__).parent / "figures"
INK, TEAL, COPPER = "#103c46", "#1c7785", "#b4673f"
SIGNALS = {"momentum": "Momentum", "low_vol": "Low volatility"}


def save(fig, name):
    FOLDER.mkdir(exist_ok=True)
    fig.savefig(FOLDER / name, dpi=180, facecolor="white")
    plt.close(fig)


def panels(title, height):
    fig, axes = plt.subplots(1, 2, figsize=(9.4, height))
    fig.subplots_adjust(left=0.085, right=0.98, top=0.735, bottom=0.12, wspace=0.28)
    fig.suptitle(title, color=INK, fontsize=14, weight="bold", y=0.985)
    for ax, label in zip(axes, SIGNALS.values()):
        ax.set_title(label, color=INK, weight="bold", fontsize=11, pad=9)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=5, colors=INK, labelsize=9)
        ax.set_axisbelow(True)
    return fig, axes


def plot_strategies(results, date):
    fig, axes = panels("Portfolio value from 100 USDT  ·  log scale", 4.2)
    for ax, signal in zip(axes, SIGNALS):
        for weight, color, label in [("equal", COPPER, "Equal weights"),
                                     ("inverse_vol", TEAL, "Inverse volatility")]:
            value = results[signal, weight].track.value
            ax.plot(value.index, value, color=color, lw=1.15, label=label)
        ax.set_yscale("log")
        ax.set_ylim(55, 9000)
        ax.set_yticks([100, 300, 1000, 3000, 8000])
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.set_xlim(value.index[0], value.index[-1])
        ax.xaxis.set_major_locator(mdates.YearLocator(2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.minorticks_off()
        ax.grid(axis="y", color="#dce5e7")
        ax.axhline(100, color=INK, lw=0.6, alpha=0.4)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center", ncol=2,
               bbox_to_anchor=(0.5, 0.924), frameon=False, labelcolor=INK)
    save(fig, "strategy-comparison.png")

    day = pd.Timestamp(date).strftime("%d %B %Y").lstrip("0")
    fig, axes = panels(f"Target weights at the {day} rebalance", 3.8)
    for ax, signal in zip(axes, SIGNALS):
        weights = results[signal, "inverse_vol"].targets.loc[date]
        weights = weights[weights > 0].sort_values(ascending=False)
        equal = results[signal, "equal"].targets.loc[date, weights.index[0]]
        ax.barh(weights.index, weights, color=TEAL, height=0.54, label="Inverse volatility")
        ax.axvline(equal, color=COPPER, linestyle="--", lw=1.8, label=f"Equal weights ({equal:.0%})")
        for row, weight in enumerate(weights):
            ax.text(0.56, row, f"{weight:.2%}", ha="right", va="center", color=INK, fontsize=9)
        ax.set_xlim(0, 0.56)
        ax.set_xticks([0, 0.1, 0.2, 0.3, 0.4])
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.grid(axis="x", color="#e2eaec")
        ax.invert_yaxis()
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center", ncol=2,
               bbox_to_anchor=(0.5, 0.92), frameon=False, labelcolor=INK)
    save(fig, "target-weights.png")


def percent_axes(title, ylabel):
    fig, ax = plt.subplots(figsize=(8, 3.7), layout="constrained")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title(title, color=INK, weight="bold", pad=12)
    ax.set_ylabel(ylabel, color=INK)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    return fig, ax


def plot_drawdowns(basket, filtered):
    fig, ax = percent_axes("Drawdowns of the same low-volatility basket", "Decline from previous peak")
    ax.plot(basket.track.drawdown, color=COPPER, lw=1.2, label="Always invested")
    ax.plot(filtered.track.drawdown, color=TEAL, lw=1.2, label="With BTC filter")
    ax.set_ylim(-0.88, 0.02)
    ax.set_xlim(basket.track.index[0], basket.track.index[-1])
    ax.legend(loc="lower left", frameon=False, labelcolor=INK)
    save(fig, "drawdowns.png")


def plot_costs(returns):
    fig, ax = percent_axes("When do trading costs change the ranking?", "Annualised return")
    ax.plot(returns.index, returns.vol_filtre, "o-", color=TEAL, label="Low volatility with BTC filter")
    ax.plot(returns.index, returns.cal_rotation, "o-", color=COPPER, label="Day-of-week rotation")
    ax.set_xticks(returns.index)
    ax.set_xlabel("Fee per purchase or sale (basis points)", color=INK)
    ax.legend(loc="upper right", frameon=False, labelcolor=INK)
    save(fig, "trading-costs.png")
