"""On traduit les choix du formulaire en paramètres pour le moteur de backtest."""

import json
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED

import pandas as pd
from flask import Flask, abort, render_template, request, send_file

from crypto_backtest import BacktestError, ConfigError, run_backtest
from crypto_backtest.config import ROOT
from crypto_backtest.sample import ALL_COINS, BASE, DEFAULT_FEE, END, EXPOSED, SCENARIOS, scenario
from crypto_backtest.study import (BASKETS, PERIODS as STUDY_DATES, RULE_PERIODS,
                                   annual_contributions, period_returns)

app = Flask(__name__, template_folder="interface", static_folder="interface/static",
            static_url_path="/interface")
DATA = ROOT / "donnees"
STUDY = ROOT / "resultats"
THEMES = {"all": "Tous les actifs", "layer-1": "Layer 1",
          "decentralized-finance-defi": "DeFi", "custom": "Ma sélection"}
SIGNALS = {"market_cap": "Capitalisation", "momentum": "Momentum",
           "low_vol": "Faible volatilité"}
WEIGHTS = {"market_cap": "Capitalisation", "equal": "Équipondération", "inverse_vol": "Inverse de la volatilité"}
RULES = {"": "Toujours investi", "btc_trend": "Tendance du BTC", "mvrv_trend": "Tendance du MVRV",
         "month_of_year": "Mois de l’année", "turn_of_month": "Passage du mois",
         "weekday": "Jours de la semaine"}
ALL_RULES = RULES | {"days_only": "Jours sans filtre", "weekend": "Week-end",
                     "fourth_friday": "Quatrième vendredi", "last_friday": "Dernier vendredi",
                     "rotation": "Rotation BTC et altcoins", "fomc": "Réunions de la Fed",
                     "calendar_mix": "Mélange calendaire", "mvrv_zscore": "MVRV standardisé"}
HORIZONS = {"total": "Période entière", "avant": "Jusqu’en novembre 2025", "apres": "Depuis décembre 2025"}
PERIODS = {"monthly": "Mensuel", "weekly": "Hebdomadaire", "daily": "Quotidien"}
METRICS = {"total_return": "Rendement total", "annual_return": "Rendement annualisé",
           "volatility": "Volatilité annualisée", "sharpe": "Ratio de Sharpe", "max_drawdown": "Drawdown max."}
MONTHS = "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()
LABELS = {key: title for key, (title, _) in SCENARIOS.items()}
# On choisit une stratégie de départ, puis son exposition et les frais séparément.
PRESETS = {"Références": ("btc", "panier"),
           "Indices de marché": ("marche", "marche_egal"),
           "Indices thématiques": ("layer1", "egal"),
           "Stratégies quantitatives": ("mom_long", "vol_long", "defi")}
MENU = {key: LABELS[key] for group in PRESETS.values() for key in group}
MENU["mom_long"] = "Momentum 30 j"
# On a les capitalisations à partir du 23 décembre et on les utilise avec deux jours de décalage.
CAP_START = "2025-12-25"


@app.template_filter("num")
def number(x, percent=False, decimals=2):
    if pd.isna(x):
        return "—"
    value = x * 100 if percent else x
    text = f"{value if round(value, decimals) else 0:,.{decimals}f}"
    if abs(x) > 1e6:
        text = f"{x * 100 if percent else x:.2e}"
    return text.replace(",", " ").replace(".", ",").replace("-", "−") + (" %" if percent else "")


@app.template_filter("jour")
def french_date(value):
    day = pd.Timestamp(value)
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def base_strategy(name):
    """On regroupe les scénarios qui ne diffèrent que par le filtre, les dates ou les frais."""
    settings = SCENARIOS[name][1].copy()
    settings.pop("exposure", None)
    for key in MENU:
        if SCENARIOS[key][1] == settings:
            return key
    return name  # Variante ouverte depuis les tableaux de l'étude.


def fee_settings(args, default):
    # Le formulaire conserve le taux saisi quand on décoche la case.
    # Les liens des études indiquent directement les frais en points de base.
    if "fee_pct" in args or "fees" in args:
        percent = args.get("fee_pct", str(DEFAULT_FEE / 100)).replace(",", ".")
        rate = round(100 * float(percent), 6)
        if not 0.01 <= rate <= 100:
            raise ConfigError("Choisissez entre 0,0001 % et 1 % par ordre ou décochez les frais.")
        return (rate if args.get("fees") == "on" else 0), rate
    rate = float(args.get("fee_bps", default))
    return rate, rate or DEFAULT_FEE


def fee_text(bps):
    # On affiche au moins deux décimales, sans arrondir 0,125 % à 0,12 %.
    if bps == int(bps):
        return f"{bps / 100:.2f}"
    return f"{bps / 100:.8f}".rstrip("0")


def parameters():
    """On part du scénario choisi, puis on reprend les modifications du formulaire."""
    args = request.args
    preset = args.get("preset", "vol_filtre")
    if preset not in SCENARIOS:
        raise ConfigError("Scénario inconnu.")
    config = scenario(preset)
    default = config["universe"]
    if isinstance(default, list):
        default = "all" if default == ALL_COINS else "custom"
    space = args.get("space", default)
    default_ref = "panier" if preset == "btc" else "btc"
    if preset in EXPOSED:
        default_ref = "vol_long"
    ref = args.get("ref", default_ref)
    if space not in THEMES or (ref not in SCENARIOS and ref not in ("none", "fees")):
        raise ConfigError("Univers ou référence inconnus.")
    if space == "custom":
        if "space" in args:
            config["universe"] = args.getlist("asset")
    else:
        config["universe"] = ALL_COINS if space == "all" else space
    for field in ("signal", "weighting", "frequency", "start", "end", "exposure"):
        config[field] = args.get(field, config[field])
    if not "2017-09-17" <= config["start"] < config["end"] <= END:
        raise ConfigError("Vérifiez les dates de la simulation.")
    try:
        n = args.get("n", config["n"])
        config["n"] = "all" if n == "all" else int(n)
        config["window"] = int(args.get("window", config["window"]))
        config["initial"] = float(args.get("initial", 100))
        # On saisit le taux en pourcentage dans le formulaire. Le moteur attend un décimal.
        config["risk_free"] = float(args.get("rate", 0)) / 100
        config["fee_bps"], rate = fee_settings(args, config["fee_bps"])
        config["mvrv_lag"] = int(args.get("mvrv_lag", config["mvrv_lag"]))
        config["trend_days"] = int(args.get("trend_days", config["trend_days"]))
        limit = float(args.get("limit", 100 * config["constraints"].get("max_weight", 1)))
        config["constraints"] = {} if limit == 100 else {"max_weight": limit / 100}
    except ValueError as exc:
        raise ConfigError("Un champ numérique est invalide.") from exc
    if config["window"] > 365 or config["trend_days"] not in (100, 200, 300):
        raise ConfigError("Fenêtre limitée à 365 jours et tendance du BTC sur 100, 200 ou 300 jours.")
    if not -0.99 <= config["risk_free"] <= 1 or not 0.01 <= config["initial"] <= 1e12:
        raise ConfigError("Vérifiez la valeur initiale et le taux sans risque.")
    return preset, config, space, ref, rate


def reference_config(config, ref, rate):
    if ref == "none":
        return None
    if ref == "fees":
        # Même portefeuille, même calendrier. On inverse seulement la case des frais.
        return config | {"fee_bps": 0 if config["fee_bps"] else rate}
    # Pour les autres références, on garde les mêmes frais.
    other = scenario(ref)
    for field in ("start", "end", "risk_free", "initial", "fee_bps"):
        other[field] = config[field]
    return other


def chart_data(result):
    return {"base": result.track.base_100.tolist(), "dd": (100 * result.track.drawdown).tolist()}


def calendar_returns(result):
    values = result.track.value
    returns = period_returns(values, "M")
    annual = period_returns(values, "Y")
    rows = {}
    for year, total in annual.items():
        months = [(name, returns.get(f"{year}-{i:02}")) for i, name in enumerate(MONTHS, 1)]
        rows[year.year] = (total, months)
    return rows


@app.get("/")
def dashboard():
    preset, config, space, ref, rate = parameters()
    reference = reference_config(config, ref, rate)
    result = run_backtest(config)
    other = run_backtest(reference) if reference else None
    # Les frais et la période ne changent pas le nom de la stratégie.
    fields = ("universe", "signal", "weighting", "window", "n", "frequency", "constraints",
              "exposure", "trend_days", "mvrv_lag")
    title = "Portefeuille personnalisé"
    for key in (preset, *SCENARIOS):
        settings = BASE | SCENARIOS[key][1]
        if all(config[k] == settings[k] for k in fields):
            title = LABELS[key]
            break

    # Les essais restent accessibles depuis leurs tableaux, sans allonger tous les menus.
    preset = base_strategy(preset)
    rules = RULES.copy()
    if config["exposure"] not in rules:
        rules[config["exposure"]] = ALL_RULES[config["exposure"]]
    fee_label = "Même stratégie sans frais" if config["fee_bps"] else "Même stratégie avec frais"
    refs = {"none": "Sans référence", "fees": fee_label, **MENU}
    if ref not in refs:
        refs[ref] = LABELS[ref]
    dates = result.track.index.strftime("%Y-%m-%d").tolist()
    chart = dict(dates=dates, main=chart_data(result), ref=chart_data(other) if other else None,
                 labels=[title, refs[ref]])
    when = request.args.get("date", config["end"])
    if when not in dates:
        raise ConfigError("Choisissez une date de composition comprise dans la simulation.")
    breakdown = {"Période entière": (config["initial"], result.contributions.sum())}
    yearly, starts = annual_contributions(result)
    if len(yearly) > 1:
        for year, gains in yearly.iterrows():
            breakdown[str(year)] = (starts.loc[year], gains)
    assets = pd.read_csv(DATA / "universe.csv")
    counts = {"all": len(assets), **assets.theme.value_counts().to_dict()}
    # Un actif trop récent n'a pas de score. On garde une case vide dans le journal.
    ranks = result.scores.rank(axis=1, ascending=False, method="first")
    cash = result.targets.get("USDT", pd.Series(0.0, index=result.targets.index))
    selection = result.track.loc[result.targets.index, "selection_date"].dt.strftime("%Y-%m-%d")
    decisions = dict(selection=selection.tolist(), rule=config["exposure"], lag=config["mvrv_lag"],
                     invested=(1 - cash).round(10).tolist(), scores=json.loads(result.scores.to_json(orient="values")),
                     ranks=ranks.fillna(0).astype(int).values.tolist(),
                     orders=result.orders.round(8).values.tolist(),
                     fees=result.track.loc[result.targets.index, "fees"].tolist(),
                     traded=result.track.loc[result.targets.index, "traded"].tolist(),
                     signal=config["signal"], usesCaps="market_cap" in (config["signal"], config["weighting"]))
    # On reprend les chiffres qui ont servi à la décision, sans refaire les calculs en JavaScript.
    fields = {"btc_trend": ["btc_previous", "btc_average"],
              "mvrv_trend": ["mvrv_known", "votes_short", "votes_long"],
              "mvrv_zscore": ["mvrv_known", "mvrv_zscore"]}
    columns = fields.get(config["exposure"], [])
    filter_info = result.track.loc[result.targets.index, columns].values.tolist() if columns else []
    return render_template("dashboard.html", page="backtest",
                           title=title, config=config, space=space, preset=preset, ref=ref,
                           result=result, other=other, chart=chart, decisions=decisions, when=when,
                           rebals=result.targets.index.strftime("%Y-%m-%d").tolist(),
                           months=calendar_returns(result), assets=assets, counts=counts,
                           invested=result.exposure, filter_info=filter_info, labels=LABELS, breakdown=breakdown,
                           start="2017-09-17", end=END, cap_start=CAP_START,
                           themes=THEMES, signals=SIGNALS, weights=WEIGHTS,
                           rules=rules, periods=PERIODS, metrics=METRICS, presets=PRESETS, menu=MENU,
                           refs=refs, fee_pct=fee_text(rate))


@app.get("/etude")
def study_page():
    """On affiche les séries de référence calculées par la commande --study."""
    def read(name):
        return pd.read_csv(STUDY / f"{name}.csv", index_col=0)

    mode = request.args.get("period", "long")
    if mode == "long":
        scores = read("long_terme")
    elif mode == "2026":
        scores = read("comparaison")
    else:
        abort(404)
    stress = pd.read_csv(STUDY / "robustesse.csv")
    starts = stress[stress.test.str.startswith("depart")].pivot(
        index="test", columns="scenario", values="total_return")
    sensitivity = stress[stress.scenario == "vol_filtre"].set_index("test")
    attribution = read("attribution_2026").contribution.sort_values()
    variants = stress[stress.test == "depart_2026"].set_index("scenario")
    return render_template("study.html", variants=variants, page="study", mode=mode, table=scores,
                           labels=LABELS, years=read("annees"), starts=starts,
                           rolling=read("glissant_365j"), attribution=attribution[attribution != 0],
                           annual_gains=read("contributions_annuelles"), sensitivity=sensitivity)


@app.get("/comparaison")
def comparison_page():
    period = request.args.get("period", "total")
    if period not in STUDY_DATES:
        abort(404)
    scores = pd.read_csv(STUDY / "croisement.csv")
    matrix = scores[scores.period == period].set_index("scenario")
    s = matrix.sharpe
    changes = [
        ("Poids égaux", s.vol_egal - s.mom_long),
        ("Poids inverses", s.vol_long - s.mom_inverse),
        ("Momentum", s.mom_inverse - s.mom_long),
        ("Faible volatilité", s.vol_long - s.vol_egal),
    ]
    removed = pd.read_csv(STUDY / "exclusions.csv")
    benchmark = pd.read_csv(STUDY / "long_terme.csv", index_col=0).loc["vol_filtre"]
    horizon = request.args.get("horizon", "total")
    if horizon not in RULE_PERIODS:
        abort(404)
    # Les règles d'exposition ont leurs propres dates, indépendantes du premier tableau.
    exposure = pd.read_csv(STUDY / "exposition.csv")
    exposure["exposure_rule"] = exposure.exposure_rule.replace("none", "")
    exposure = {key: rows.set_index("exposure_rule") for key, rows in exposure.groupby(["period", "basket"])}
    return render_template("comparison.html", page="comparison", period=period,
                           dates=STUDY_DATES[period], matrix=matrix, changes=changes,
                           scale=max(abs(x) for _, x in changes) or 1,
                           removed=removed, benchmark=benchmark, coins=ALL_COINS,
                           exposure=exposure, baskets=BASKETS, rules=RULES, labels=LABELS,
                           horizons=HORIZONS, horizon=horizon, interval=RULE_PERIODS[horizon])


@app.get("/essais")
def trials_page():
    horizon = request.args.get("horizon", "total")
    if horizon not in RULE_PERIODS:
        abort(404)
    table = pd.read_csv(STUDY / "essai_regles.csv")
    rows = table[table.period == horizon].set_index("scenario")
    return render_template("trials.html", page="trials", table=rows, labels=LABELS,
                           horizons=HORIZONS, horizon=horizon, interval=RULE_PERIODS[horizon])


@app.get("/donnees")
def data_page():
    assets = pd.read_csv(DATA / "universe.csv")
    prices = pd.read_csv(DATA / "prices.csv", index_col="date")
    caps = pd.read_csv(DATA / "caps.csv", index_col="date")
    mvrv = pd.read_csv(DATA / "mvrv.csv", index_col="date")
    controls = pd.read_csv(STUDY / "controle_archives.csv")
    initial = prices.loc["2019-12-01":"2019-12-31"].notna().all().sum()
    return render_template("data.html", page="data", assets=assets, prices=prices, caps=caps, mvrv=mvrv,
                           controls=controls, initial=initial, themes=THEMES,
                           count=int(prices.count().sum()), first=prices.apply(pd.Series.first_valid_index))


@app.get("/donnees/<name>")
def download(name):
    if name not in ("prices", "caps", "universe", "mvrv"):
        abort(404)
    return send_file(DATA / f"{name}.csv", mimetype="text/csv", as_attachment=True)


@app.get("/rapport")
def report():
    return send_file(ROOT / "Documentation.pdf")


@app.get("/bilan")
def summary():
    return send_file(STUDY / "Bilan.pdf")


@app.get("/logo")
def logo():
    return send_file(ROOT / "documentation" / "images" / "logo-dauphine.jpg")


@app.get("/export")
def export():
    # On prépare le ZIP en mémoire pour éviter de laisser des fichiers après chaque export.
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        if request.args.get("study"):
            for path in STUDY.glob("*.csv"):
                archive.write(path, path.name)
        else:
            _, config, _, ref, rate = parameters()
            configs = {"simulation": config}
            if ref != "none":
                name = ref
                if ref == "fees":
                    name = "sans_frais" if config["fee_bps"] else "avec_frais"
                configs["reference_" + name] = reference_config(config, ref, rate)
            for key, conf in configs.items():
                archive.writestr(f"{key}/config.json", json.dumps(conf, indent=2))
                for name, table in run_backtest(conf).tables().items():
                    archive.writestr(f"{key}/{name}.csv", table.to_csv())
    buffer.seek(0)
    return send_file(buffer, download_name="backtest_crypto.zip", as_attachment=True)


@app.errorhandler(BacktestError)
def handle_error(error):
    return render_template("error.html", page="", error=str(error)), 400


if __name__ == "__main__":
    import sys
    import webbrowser
    from socket import socket
    from werkzeug.serving import make_server

    host = "127.0.0.1"
    port = 8766
    # Si une autre copie tourne encore, on laisse le système choisir un port libre.
    with socket() as test:
        test.settimeout(0.5)
        if test.connect_ex((host, port)) == 0:
            print("Le port 8766 est déjà utilisé. On ouvre cette copie sur un autre port.")
            port = 0

    # On ouvre le navigateur seulement une fois le serveur prêt, à sa propre adresse.
    with make_server(host, port, app, threaded=True) as server:
        url = f"http://{host}:{server.server_port}/"
        print(f"Projet Python POO - {url} - Ctrl+C pour arrêter le serveur", flush=True)
        if "--ouvrir" in sys.argv:
            webbrowser.open(url)
        server.serve_forever()
