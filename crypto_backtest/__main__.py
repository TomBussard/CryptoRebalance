"""Commandes de démonstration et de collecte."""

import argparse

import pandas as pd

from . import BacktestError, run_backtest
from .config import ROOT
from .sample import END, GROUPS, PRICE_START, SCENARIOS, scenario


def main():
    parser = argparse.ArgumentParser(description="Backtests crypto du projet POO")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Contrôler des clôtures sur les archives Binance")
    group.add_argument("--collect", action="store_true", help="Télécharger un nouveau jeu de CSV")
    group.add_argument("--study", action="store_true", help="Reproduire l'étude sur les CSV fournis")
    parser.add_argument("--folder", type=str, help="Dossier CSV à lire ou à créer")
    group.add_argument("--scenario", choices=SCENARIOS, help="Un seul scénario à exécuter")
    args = parser.parse_args()
    # On garde les nouveaux calculs à part pour pouvoir les comparer aux tableaux fournis.
    output = ROOT / "exports"
    if args.check:
        from .checks import check_prices
        if args.folder:
            parser.error("Le contrôle vise les CSV fournis.")
        print(f"{check_prices(output)} clôtures vérifiées. Voir {output / 'controle_archives.csv'}")
        return
    if args.study:
        from .study import write_study
        if args.folder:
            parser.error("L'étude reprend les CSV datés inclus dans le projet.")
        write_study(output / "etude")
        print(f"Étude disponible dans {output / 'etude'}")
        return
    if args.collect:
        from .collect import Collector
        folder = ROOT / (args.folder or "cache")
        if folder.resolve() == (ROOT / "donnees").resolve():
            parser.error("Choisissez un autre dossier pour préserver les CSV fournis.")
        print(f"Collecte publique dans {folder} (plusieurs minutes)...")
        Collector().download(folder, GROUPS, PRICE_START, END, with_mvrv=True)
        print("Collecte terminée.")
        return

    metrics = {}
    for key in [args.scenario] if args.scenario else SCENARIOS:
        config = scenario(key)
        if args.folder:
            config["folder"] = args.folder
        result = run_backtest(config)
        result.export(output / key)
        metrics[key] = dict(start=config["start"], end=config["end"],
                            fee_bps=config["fee_bps"], **result.metrics)
        print(f"{SCENARIOS[key][0]:24} {result}")
    if not args.scenario:
        pd.DataFrame(metrics).T.to_csv(output / "comparaison.csv", index_label="scenario")
    print(f"Résultats disponibles dans {output}")


if __name__ == "__main__":
    try:
        main()
    except BacktestError as error:
        raise SystemExit(str(error)) from error
