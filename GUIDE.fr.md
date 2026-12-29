# Projet Python POO

**Daphné Lotterie, Tom Bussard et Clement Calviac** · Université Paris Dauphine – PSL · M2  
Programmation orientée objet en Python · Projet 2026

Faut-il surtout bien choisir les actifs, bien les pondérer ou savoir quand investir ? Le projet compare des portefeuilles sans vente à découvert en changeant une seule de ces décisions à la fois. Une même fonction, `run_backtest(config)`, calcule les indices de marché, les indices thématiques et les stratégies quantitatives. L’application locale et la ligne de commande appellent cette fonction.

- [Documentation](Documentation.pdf) — architecture, règles de calcul, hypothèses, décisions et résultats.
- [Bilan en deux pages](resultats/Bilan.pdf) — performance, risque, exposition et concentration.
- [Données](donnees/) et [tableaux de l’étude](resultats/) — entrées et résultats datés, utilisables hors ligne.

## Démarrage

Décompresser l’archive avant de lancer le projet. On a testé la version 64 bits de **Python 3.12** sous Windows. Une connexion Internet est nécessaire à la première installation des dépendances. Les simulations sur CSV, les graphiques et les tests fonctionnent ensuite sans accès réseau, compte ni clé.

**Sous Windows**, double-cliquer sur `LANCER.cmd`. Le script prépare l’environnement `.venv` et ouvre le navigateur quand le serveur est prêt. Garder la console ouverte et utiliser **Ctrl+C** pour arrêter le serveur.

Par défaut, l’adresse est [http://127.0.0.1:8766/](http://127.0.0.1:8766/). Si une autre copie est déjà ouverte, le lanceur choisit un port libre. Dans ce cas, utiliser l’adresse affichée dans la nouvelle console. Pour retrouver les liens de ce README et du rapport après une mise à jour, fermer les anciennes consoles du projet avant de relancer.

**Installation manuelle dans PowerShell**, depuis le dossier contenant `app.py` et `requirements.txt`. Vérifier que `python --version` affiche Python 3.12. Si plusieurs versions coexistent, on peut remplacer la première commande par `py -3.12 -m venv .venv`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --ouvrir
```

Sous macOS ou Linux, créer l’environnement avec `python3.12 -m venv .venv` puis remplacer `.\.venv\Scripts\python.exe` par `.venv/bin/python`. Les commandes suivantes utilisent `python` dans l’environnement activé. Sous Windows, on peut aussi conserver le chemin complet `.\.venv\Scripts\python.exe` à la place de `python`.

## Reproduire les calculs

| Commande | Effet |
|---|---|
| `python -m pytest -q` | Exécute les tests hors ligne. Sous Windows, `LANCER.cmd --test` lance aussi les tests. |
| `python -m crypto_backtest --scenario vol_filtre` | Recalcule un portefeuille et ses sept CSV dans `exports/vol_filtre/`. |
| `python -m crypto_backtest --scenario cal_rotation` | Relance la rotation entre BTC, altcoins et réserve en USDT. |
| `python -m crypto_backtest` | Calcule les 34 scénarios de [sample.py](crypto_backtest/sample.py) et un récapitulatif avec les dates et les frais. |
| `python -m crypto_backtest --study` | Reproduit les onze tableaux de l’étude dans `exports/etude/`. Les deux contrôles de sources datés restent à part dans `resultats/`. |
| `python -m crypto_backtest --check` | Contrôle en ligne de 815 clôtures sur 30 archives Binance avec vérification des sommes SHA-256. Écrit `exports/controle_archives.csv`. |
| `python -m crypto_backtest --help` | Affiche les options et tous les noms de scénarios. |

### Choisir une stratégie et régler les frais

Le menu **Stratégie de départ** propose neuf portefeuilles. Deux servent de références (BTC et panier équipondéré), quatre illustrent les indices de marché et Layer 1, trois utilisent le momentum ou la faible volatilité. On choisit ensuite l’exposition. Par exemple, pour reproduire le portefeuille d’accueil, on prend **Faible volatilité**, puis **Tendance du BTC** sur 200 jours. Les liens des études conservent leurs propres paramètres pour reproduire les 34 scénarios.

1. Cocher **Frais par ordre** pour appliquer le taux affiché à chaque achat ou vente. Le taux proposé est de **0,10 %**. On peut le modifier puis cliquer sur **Lancer le backtest**. Décocher la case ramène les frais à zéro sans effacer le taux saisi. Le réglage est conservé quand on change de stratégie dans ce menu.
2. Dans **Comparer à**, choisir **Même stratégie sans frais** ou **Même stratégie avec frais** selon la case. Les deux simulations gardent les mêmes décisions et les mêmes poids cibles. Le ZIP contient les deux configurations et les CSV correspondants.
3. [Reproduire la comparaison](http://127.0.0.1:8766/?preset=vol_filtre&ref=fees&fees=on&fee_pct=0.10) sur 100 USDT du 1er janvier 2020 au 20 décembre 2026. On obtient 3 104,47 USDT sans frais et 2 955,37 USDT avec frais. L’écart de 149,10 USDT diffère des 96,33 USDT de commissions car chaque prélèvement modifie le capital réinvesti.

### Quatre autres manipulations dans l’application

1. Dans [Étude, vue 2026](http://127.0.0.1:8766/etude?period=2026), ouvrir [la décision du 1er juillet](http://127.0.0.1:8766/?preset=marche&date=2026-07-01#decision). Les capitalisations du 29 juin placent LINK au huitième rang et ADA au neuvième. Le journal explique l’achat de LINK et la vente d’ADA.
2. Dans [Comparaison](http://127.0.0.1:8766/comparaison), lire le tableau par ligne pour modifier uniquement les poids, par colonne pour changer uniquement le signal. La section suivante garde le portefeuille et change la règle d’exposition. Cliquer sur une case ouvre sa simulation. Les retraits d’actifs sont calculés séparément sur la période longue.
3. Dans [Backtest](http://127.0.0.1:8766/), cliquer sur la courbe pour changer la date des poids. Les zones grisées correspondent à la réserve en USDT. Déplier les contributions puis choisir 2021 pour isoler le rôle de BNB. L’export ZIP réunit la configuration JSON et les sept CSV de chaque portefeuille affiché.
4. Dans [Essais](http://127.0.0.1:8766/essais), comparer la rotation avant et après frais. Choisir « Depuis décembre 2025 », puis ouvrir la ligne du dernier vendredi pour comparer les deux calendriers sur cette période.

*Étude*, *Comparaison* et *Essais* lisent les tableaux de référence dans `resultats/`. Les calculs du terminal écrivent dans `exports/`. L’application prépare les téléchargements en mémoire. Le fichier `exports/comparaison.csv` récapitule les 34 scénarios. Le fichier `resultats/comparaison.csv` compare uniquement les portefeuilles sur 2026, hors frais.

## Utilisation depuis Python

Les exemples s’exécutent depuis la racine du dossier, dans un script ou dans une console Python. Les blocs ci-dessous se suivent.

### Indice de marché

```python
from crypto_backtest import run_backtest
from crypto_backtest.sample import ALL_COINS

marche = {
    "start": "2026-01-01",
    "end": "2026-12-20",
    "universe": ALL_COINS,
    "signal": "market_cap",
    "n": 8,
    "window": 30,
    "weighting": "market_cap",
    "constraints": {"max_weight": 0.30},
    "frequency": "monthly",
    "initial": 100,
    "source": "csv",
    "risk_free": 0,
    "fee_bps": 0,
    "exposure": "",
}
resultat = run_backtest(marche)
print(resultat)
print(resultat.targets.head())
print(resultat.metrics)
resultat.export("exports/exemple_marche")
```

On obtient une base finale de **51,74** et un rendement de **−48,26 %**. Le dictionnaire d’origine reste disponible pour construire des variantes. L’opérateur `|` crée un nouveau dictionnaire. Il garde les objets imbriqués quand on ne les remplace pas. Pour éviter qu’une modification des contraintes ou de la liste des actifs se propage à un autre appel, `scenario()` effectue une copie profonde.

### Indice thématique, variante équipondérée et combinaison DeFi

```python
layer1 = marche | {
    "universe": "layer-1", "n": 5, "constraints": {"max_weight": 0.35}
}
egal = layer1 | {"weighting": "equal", "constraints": {}}
defi = marche | {
    "universe": "decentralized-finance-defi", "n": 3,
    "signal": "momentum", "weighting": "inverse_vol",
    "constraints": {"max_weight": 0.45}
}
for config in [layer1, egal, defi]:
    print(run_backtest(config))
```

L’indice équipondéré conserve la sélection par taille. Il lui faut donc encore les capitalisations historiques. Dans la variante DeFi, le classement utilise les prix et les poids dépendent de la volatilité.

### Stratégie de prix sur plusieurs années

```python
vol = dict(
    start="2020-01-01", end="2026-12-20", universe=ALL_COINS,
    signal="low_vol", window=30, n=5, weighting="inverse_vol",
    frequency="monthly", source="csv", initial=100,
    constraints={}, risk_free=0, fee_bps=10, exposure="btc_trend"
)
filtre = run_backtest(vol)
sans_filtre = run_backtest(vol | {"exposure": ""})
avec_mvrv = run_backtest(vol | {"exposure": "mvrv_trend"})
avec_delai = run_backtest(vol | {"exposure": "mvrv_trend", "mvrv_lag": 2})
print(filtre, sans_filtre, avec_mvrv, sep="\n")
print(filtre.contributions.sum().sort_values())
```

On peut également partir de `scenario("vol_filtre")` dans `crypto_backtest.sample`. Pour obtenir le même calendrier de passage en réserve sur Bitcoin seul, utiliser `scenario("btc_filtre")`.

### Paramètres de la fonction

| Clé | Valeur attendue et règle |
|---|---|
| `start`, `end` | Obligatoires. Dates incluses `AAAA-MM-JJ`. La première clôture fixe la base 100. |
| `universe` | Obligatoire. Liste d’identifiants CoinGecko, par exemple `["bitcoin", "ethereum"]`, ou l’un des thèmes fournis, `layer-1` ou `decentralized-finance-defi`. |
| `signal` | `market_cap` par défaut, `momentum` ou `low_vol`. Les scores élevés passent en premier, puis le symbole départage les égalités. |
| `n` | Nombre de lignes retenues, 5 par défaut. `"all"` retient tous les candidats admissibles. |
| `window` | Nombre de rendements par fenêtre, 30 par défaut. Au moins deux rendements pour la volatilité. |
| `min_history` | 31 clôtures consécutives par défaut. Le moteur allonge cet historique si le signal ou la pondération l’exige. |
| `weighting` | `market_cap` par défaut, `equal` ou `inverse_vol`. L’inverse d’une volatilité nulle est refusé. |
| `constraints` | `{}` par défaut. Avec `{"max_weight": 0.30}`, une ligne peut peser au plus 30 % à la sélection. L’excédent est redistribué proportionnellement. |
| `frequency` | `monthly` par défaut, `weekly` ou `daily`. Sélection initiale, puis premier jour du mois, tous les sept jours depuis le début ou chaque journée. |
| `initial` | Valeur de départ positive en USDT, 100 par défaut. La base 100 est conservée séparément. |
| `risk_free` | Taux annuel décimal, 0 par défaut. `0.02` signifie 2 %. Il intervient dans le Sharpe. |
| `fee_bps` | De 0 à 100 points de base, 0 par défaut. `10` applique 0,10 % sur chaque achat et chaque vente au rééquilibrage. |
| `exposure` | Texte vide par défaut, le portefeuille reste investi. Sinon `btc_trend`, `mvrv_trend`, `month_of_year`, `turn_of_month` ou `weekday`. La règle fixe la part investie. Le reste attend en USDT. [Autres règles disponibles](#onze-essais-et-un-contrôle). |
| `trend_days` | Durée de la moyenne utilisée par `btc_trend`, 200 jours par défaut et 2 au minimum. Les autres règles l’ignorent. |
| `mvrv_lag` | Retard du MVRV en jours. Valeurs autorisées pour les deux règles MVRV, 1 par défaut et 2 pour la sensibilité. |
| `source`, `folder` | `"csv"` lit `donnees/` par défaut. `"api"` collecte dans `cache/` puis relit les CSV. `folder` permet de choisir un autre dossier. |

L’interface exprime le plafond, le taux sans risque et les frais en pourcentage. Dans le JSON du moteur, `fee_bps` reste en points de base. Par exemple, 0,10 % donne `fee_bps=10`. Une référence classique reprend les dates, le capital, le taux sans risque et les frais du portefeuille. Pour isoler le coût des transactions, la comparaison de la stratégie avec elle-même ne change que `fee_bps`.

## Structure et choix de programmation

```text
projet_backtest_crypto/
├── app.py                       Formulaires, comparaisons et téléchargements Flask
├── LANCER.cmd                   Démarrage Windows
├── crypto_backtest/
│   ├── __init__.py              Fonction et exceptions publiques
│   ├── __main__.py              Commandes de calcul et de collecte
│   ├── config.py, sample.py     Configuration, univers et scénarios
│   ├── collect.py, data.py      API, CSV et vérifications des données
│   ├── strategies.py            Signaux, pondérations et plafond
│   ├── exposure.py              Règles qui fixent la part investie
│   ├── trials.py                Calendriers, rotations et MVRV standardisé
│   ├── engine.py                Boucle quotidienne et objet résultat
│   ├── study.py                 Comparaisons et tests de sensibilité
│   ├── checks.py                Contrôle facultatif des archives Binance
│   └── errors.py                Exceptions du package
├── donnees/                     Prix, capitalisations, MVRV et univers
├── interface/                   Gabarits HTML, CSS, JavaScript et police locale
├── resultats/                   Tableaux datés, contrôles et bilan court
├── tests/                       Tests pytest
├── documentation/               Sources LaTeX, logo et courbes
└── Documentation.pdf            Rapport complet
```

- **Héritage.** `CsvDataSource` et `ApiDataSource` implémentent la méthode `load` de la classe abstraite `DataSource`. La collecte est relue par le même lecteur CSV que les fichiers locaux.
- **Composition.** `Strategy` combine un signal, une pondération, des contraintes et une règle d’exposition. Le moteur s’occupe de la valorisation. Les configurations suffisent pour combiner les règles.
- **Classes de données.** `Config` valide les entrées dans `__post_init__`. `BacktestResult` conserve les tableaux, fournit `__str__` et expose `export`.
- **Exceptions.** `ConfigError`, `DataError` et `ConstraintError` héritent de `BacktestError`. On peut les intercepter dans un script. L’application affiche un message explicatif.
- **Décorateur.** Avec `@register_signal("momentum")`, on associe la clé `momentum` à `MomentumSignal`. `Strategy` retrouve ensuite la classe à partir de la configuration. `@register_exposure` fait de même pour les règles d’exposition. Les pondérations et les contraintes ont chacune leur propre dictionnaire.

### Ajouter un signal

On peut essayer la règle opposée au momentum dans un script séparé. Le décorateur enregistre le signal dans le processus courant. Pour l’utiliser lors de chaque lancement, placer la classe dans `strategies.py` après `MomentumSignal`.

```python
from crypto_backtest import run_backtest
from crypto_backtest.sample import scenario
from crypto_backtest.strategies import MomentumSignal, register_signal

@register_signal("reversal")
class Reversal(MomentumSignal):
    def scores(self, prices, caps):
        return -super().scores(prices, caps)

print(run_backtest(scenario("mom_long") | {"signal": "reversal"}))
```

### Ajouter une pondération qui a besoin de plus de données

`Strategy` prend le maximum entre `min_history`, l’historique du signal et celui de la pondération. La stratégie demande les capitalisations dès qu’un de ses deux composants en a besoin. L’exemple ci-dessous prend les cinq plus grandes capitalisations Layer 1, puis utilise 90 rendements pour les pondérer. Le signal de taille n’a besoin que d’une clôture et la pondération en demande 91.

```python
from crypto_backtest import run_backtest
from crypto_backtest.sample import scenario
from crypto_backtest.strategies import InverseVolWeight, WEIGHTINGS

class InverseVol90(InverseVolWeight):
    def __init__(self, window):
        super().__init__(90)

WEIGHTINGS["inverse_90"] = InverseVol90
test = run_backtest(scenario("layer1") | {"weighting": "inverse_90"})
print(test.targets.head())
```

On peut aussi créer une classe dérivée de `Weighting`, préciser `history`, `needs_caps` et définir `weights(prices, caps)`. Une contrainte expose `apply(weights)` et s’inscrit dans `CONSTRAINTS`. Les tests ajoutent un signal, une pondération et une contrainte sans changer la boucle du moteur.

### Sorties d’un scénario

| Objet | CSV | Contenu |
|---|---|---|
| `resultat.track` | `track_record.csv` | Valeur, base 100, drawdown, montant échangé, frais, date du classement (`selection_date`) et, selon la règle, cours et moyenne du BTC ou valeur connue du MVRV et votes ou score standardisé |
| `resultat.targets` | `target_weights.csv` | Poids cibles aux dates de décision |
| `resultat.weights` | `daily_weights.csv` | Poids effectifs chaque jour après les transactions |
| `resultat.orders` | `orders.csv` | Ordres signés en USDT à chaque décision. Somme des valeurs absolues égale au volume échangé hors réserve. La première ligne est nulle. |
| `resultat.metrics` | `metrics.csv` | Rendement total et annualisé, volatilité annualisée, Sharpe et drawdown maximal |
| `resultat.scores` | `scores.csv` | Derniers scores disponibles à chaque décision. Une cellule vide indique un actif non admissible |
| `resultat.contributions` | `contributions.csv` | Gains et pertes quotidiens par actif et frais négatifs, divisés par le capital initial |

Les rendements et les poids dans les CSV sont des décimaux. Un poids de `0.3` correspond à 30 %. La somme des contributions de tous les jours, frais compris, égale le rendement total. Les fichiers utilisent le point décimal et la virgule comme séparateur.

## Données et chronologie

On a arrêté l’historique au **20 décembre 2026**. L’univers a été relevé le 22 décembre 2026. Les 12 actifs Layer 1 assurent un historique long et les 6 candidats DeFi ont des dates d’entrée variées. On choisit ces 18 candidats parmi les paires encore cotées. Au 1er janvier 2020, 11 d’entre eux ont les 31 clôtures requises. L’appartenance de chaque candidat à son thème est vérifiée à la collecte. Les listes constituent des sous-ensembles des catégories CoinGecko.

| Entrée | Origine et couverture |
|---|---|
| [prices.csv](donnees/prices.csv) | Binance Spot, paires USDT. 49 028 clôtures sur 3 413 jours du 17 août 2017 au 20 décembre 2026. Les dates initiales varient selon les paires. |
| [caps.csv](donnees/caps.csv) | CoinGecko, 6 534 capitalisations en USD à minuit UTC du 23 décembre 2025 au 20 décembre 2026. |
| [mvrv.csv](donnees/mvrv.csv) | Coin Metrics, accès public. 4 007 valeurs du [MVRV du BTC](https://coverage.coinmetrics.io/asset-metrics/CapMVRVCur) du 1er janvier 2016 au 20 décembre 2026. On utilise J−1 ou J−2 et on exige au moins deux ans d’historique avant le test. |
| [universe.csv](donnees/universe.csv) | Identifiant CoinGecko, thème, symbole, paire et première clôture attendue dans l’archive (`first_expected`). `current_cap_usd` décrit la collecte et ne sert jamais aux décisions passées. |

1. Pour décider à la clôture de J, on lit les prix jusqu’à J−1 et les capitalisations de J−2 à 0 h UTC. Ce décalage laisse une marge de publication. Les classements par taille sont refusés si une capitalisation requise manque.
2. On impose au moins 31 clôtures consécutives par défaut. Les actifs trop récents attendent la prochaine sélection. Face à une réponse vide ou décalée, le collecteur demande la première bougie de la paire avant de conclure à une cotation tardive. Un trou dans une série commencée ou l’absence de preuve de cotation lève `DataError`.
3. On valorise les anciennes quantités avec les prix de J. Après déduction des frais sur les montants achetés et vendus, les nouvelles quantités s’appliquent de J à J+1. Aucun coût n’est imputé à la constitution initiale ni à une liquidation finale fictive.
4. Si seule l’exposition change, on reprend les poids relatifs du dernier classement. Entre deux décisions, les poids évoluent avec les prix. Le plafond s’applique aux cibles. Le portefeuille reste acheteur ou en USDT sans rémunération. Il n’y a ni levier, ni ordres réels, ni modèle de carnet d’ordres.

Les rendements quotidiens simples sont calculés sur la valeur nette. Avec `T` rendements, le taux de croissance annualisé vaut `(V_fin / V_début) ** (365 / T) - 1`. On multiplie l’écart-type d’échantillon par `sqrt(365)`. Le Sharpe annualisé divise l’excès moyen quotidien par l’écart-type quotidien, puis multiplie par `sqrt(365)`. Le taux quotidien vaut `(1 + risk_free) ** (1 / 365) - 1`. Il faut au moins deux rendements pour estimer l’écart-type. Une volatilité nulle rend le Sharpe indéfini. L’application affiche un tiret pour les valeurs indisponibles. Le drawdown maximal est le minimum de `valeur / plus_haut_passé - 1`.

### Relancer une collecte publique

La commande `python -m crypto_backtest --collect --folder cache` enregistre une collecte distincte. On peut la relire avec `python -m crypto_backtest --scenario vol_filtre --folder cache`. Un dossier de collecte existant peut voir ses CSV remplacés. Utiliser un dossier séparé pour chaque nouvelle collecte. L’application continue à lire les fichiers datés de `donnees/`.

Les appels CoinGecko sont espacés de 13 secondes, avec trois tentatives au maximum. Le collecteur parcourt les pages de 100 tickers et de 250 membres, vérifie les paires en USDT et exclut la journée UTC inachevée. Les deux thèmes de démonstration sont limités aux candidats de `sample.py`. Une collecte en ligne peut varier selon la disponibilité des paires, les révisions et les quotas des services.

La dépendance `websockets` est fixée à la version testée avec `python-binance`. Cette bibliothèque importe une ancienne interface WebSocket, même pour les requêtes de prix en HTTP. Le mode de diagnostic Python `-W error` transforme son avertissement en erreur à l’import. Les commandes standard ci-dessous utilisent uniquement les API publiques et fonctionnent sans clé.

Voici un exemple en ligne sur deux actifs. Le choix du momentum et de l’équipondération permet de n’utiliser que des prix historiques. La liste est donnée en identifiants CoinGecko.

```python
from crypto_backtest import run_backtest

en_ligne = dict(
    start="2024-01-01", end="2024-06-30",
    source="api", folder="cache/exemple_btc_eth",
    universe=["bitcoin", "ethereum"], n=2,
    signal="momentum", window=30, weighting="equal"
)
print(run_backtest(en_ligne))
print(run_backtest(en_ligne | {"source": "csv"}))
```

Avec la limite glissante de 365 jours, une nouvelle collecte gratuite ne retrouvera pas forcément les capitalisations historiques de 2026. Le dossier `donnees/` reste la référence. Les stratégies de prix peuvent utiliser un historique beaucoup plus long.

### Contrôler une cotation tardive

Dans l’exemple en ligne, remplacer la liste par `["bitcoin", "pendle"]`, les dates par `"2020-01-01"` et `"2020-12-31"`, le dossier par `"cache/cotation"` et `n` par 1. Les deux sources retiennent le BTC seul, pour une base finale de 401,67. Le premier cours de PENDLE/USDT date du 3 juillet 2023. Avec deux actifs demandés, les deux sources lèvent `DataError`. Les tests dans [test_sources.py](tests/test_sources.py) simulent aussi une coupure de données et une arrivée en cours de période, sans accès réseau.

## Lecture des résultats

### Quel rôle jouent le classement et la pondération ?

Même horizon, cinq actifs parmi ceux qui sont admissibles, fenêtre de 30 jours, rééquilibrage mensuel, 10 points de base par achat et par vente, taux sans risque nul, sans filtre. Le tableau donne les Sharpe annualisés.

| Sélection et horizon | Poids égaux | Poids inverses de la volatilité |
|---|---:|---:|
| Momentum du 01/01/2020 au 20/12/2026 | 0,773 | 0,843 |
| Faible volatilité sur les mêmes dates | 0,987 | 1,064 |
| Momentum du 01/01/2026 au 20/12/2026 | −0,767 | −0,705 |
| Faible volatilité sur les mêmes dates | −1,206 | −1,261 |

Sur la période longue, à poids égaux, passer du momentum à la faible volatilité ajoute 0,214 au Sharpe. En 2026 seule, le momentum est devant pour les deux pondérations. Les [20 simulations croisées](resultats/croisement.csv) comprennent aussi deux périodes disjointes, 2020 à 2022 et 2023 à 2026. C’est une analyse rétrospective. On ne choisit pas les règles en fonction du meilleur Sharpe observé.

### Effet du filtre et de l’univers

Sur 2 546 clôtures depuis 2020, la faible volatilité passe de 63,38 % à 62,52 % de rendement annualisé avec la tendance du BTC. On est investi sur 1 489 des 2 545 intervalles entre deux clôtures, soit 58,51 %. Le recul maximal passe de −76,91 % à −60,35 %. Les phases en réserve réduisent le risque sur cet échantillon et font manquer une partie de la reprise de 2023. Le [tableau long](resultats/long_terme.csv) compare les quatre stratégies par paires.

- [Contributions annuelles](resultats/contributions_annuelles.csv). BNB apporte 186,51 points sur les 272,37 % gagnés en 2021 par la faible volatilité filtrée. Chaque contribution est rapportée au capital disponible en début d’année.
- [Retrait d’un actif](resultats/exclusions.csv). On enlève un candidat puis on recompose les 84 portefeuilles. Sans BNB, la performance annualisée de la stratégie filtrée passe à 49,41 %. Un retrait modifie aussi les autres poids. Le filtre reste fondé sur le BTC, même si on ne le détient plus.
- [Robustesse](resultats/robustesse.csv). En conservant les 11 actifs admissibles dès janvier 2020, le rendement annualisé atteint 57,27 %. Le tableau fait aussi varier la date de départ, les frais et la durée du filtre. Les [rendements annuels](resultats/annees.csv) prennent la clôture du 31 décembre précédent comme point de départ lorsqu’elle existe.
- [Fenêtres glissantes](resultats/glissant_365j.csv). La version filtrée dépasse le BTC sur 70,15 % des 2 181 fenêtres de 365 jours. Deux fenêtres consécutives partagent 364 rendements, ce qui empêche de les traiter comme autant d’essais indépendants.

### Quand être investi ?

La tendance du BTC est une règle parmi cinq. Chacune multiplie les poids du portefeuille par une part comprise entre 0 et 100 %, sans changer les actifs choisis. Les quatre autres lisent le MVRV du Bitcoin, le mois, le passage d’un mois à l’autre ou le jour de la semaine. Sharpe net de 10 points de base par ordre, du 01/01/2020 au 20/12/2026.

| Règle d’exposition | Bitcoin | Panier équipondéré | Momentum | Faible volatilité |
|---|---:|---:|---:|---:|
| Toujours investi | 0,75 | 0,92 | 0,77 | 1,06 |
| Tendance du BTC | 0,70 | 0,90 | 0,77 | 1,16 |
| Tendance du MVRV | 1,11 | 1,19 | 0,96 | 1,36 |
| Mois de l'année | 1,54 | 1,44 | 1,14 | 1,45 |
| Passage du mois | 0,87 | 1,06 | 1,10 | 1,10 |
| Jours de la semaine | 0,98 | 1,14 | 0,94 | 1,31 |

Dans le [tableau des expositions](resultats/exposition.csv), on distingue la règle, le panier et les dates. Le tableau suivant porte sur les cinq actifs de faible volatilité pondérés par l’inverse de leur volatilité. Le témoin vise une part fixe égale à l’exposition moyenne observée de la règle. Il rétablit cette cible aux **mêmes dates**, avec les mêmes poids relatifs et les mêmes frais. Les poids peuvent dériver entre deux ordres. La moyenne n’est connue qu’à la fin du test.

| Règle | Net par an | Témoin par an | Recul maximal | Recul du témoin | Exposition moyenne | t sur la période entière |
|---|---:|---:|---:|---:|---:|---:|
| Tendance du BTC | 62,52 % | 42,78 % | −60,35 % | −54,55 % | 58,51 % | 1,63 |
| Tendance du MVRV | 68,96 % | 34,36 % | −43,25 % | −47,43 % | 48,33 % | 2,49 |
| Mois de l’année | 28,12 % | 14,99 % | −22,15 % | −21,51 % | 19,26 % | 2,79 |
| Passage du mois | 21,19 % | 12,11 % | −31,14 % | −19,16 % | 17,29 % | 1,22 |
| Jours de la semaine | 58,80 % | 24,53 % | −52,53 % | −41,38 % | 40,59 % | 2,44 |

Avec le filtre BTC, la baisse maximale est moins forte qu’en restant investi, mais plus forte que pour le témoin. Seul le MVRV améliore ici le rendement **et** le recul maximal par rapport à son témoin. La saisonnalité a le Sharpe le plus élevé et reste peu exposée.

Pour chaque journée, on soustrait le rendement net du témoin de celui de la règle. `timing_annual` est 365 fois la moyenne de ces écarts. `timing_t` divise leur moyenne quotidienne par son erreur type [Newey-West](https://www.statsmodels.org/stable/generated/statsmodels.stats.sandwich_covariance.cov_hac.html), avec sept retards et des poids de Bartlett. L’indicateur est descriptif. Le choix de la règle et du témoin utilise l’échantillon observé.

**Retrouver une décision.** Dans le [journal du 22 mai 2026](http://127.0.0.1:8766/?preset=vol_mvrv&date=2026-05-22#decision), le dernier classement date du 1er mai. Le MVRV du 21 mai vaut 1,431840. Un vote court sur deux et deux votes longs sur trois fixent la part risquée à `(1/2 + 2/3) / 2`, soit 58,33 %. Les colonnes `mvrv_known`, `votes_short` et `votes_long` du suivi quotidien permettent de le vérifier.

**Délai de publication.** Le MVRV rapporte la capitalisation de marché du BTC à sa capitalisation réalisée. Le filtre fait la moyenne de deux votes de même poids. Le premier compare les moyennes exponentielles sur 1 et 30, puis 1 et 60 jours. Le second compare 3 jours à 90, 120 et 180 jours. Chaque comparaison favorable apporte sa fraction du vote. On teste un jour supplémentaire de décalage. Le rendement annualisé passe de 68,96 % à 73,21 % sur l’ensemble de la période. Du 1er décembre 2025 au 20 décembre 2026, le rendement **cumulé** passe au contraire de +4,55 % à +1,46 %. Sur ce dernier intervalle, le t à J−1 est de 1,39. Ces deux dates de départ donnent des conclusions différentes sur l’effet du délai.

### Onze essais et un contrôle

Les [onze essais](resultats/essai_regles.csv) utilisent le même moteur. Le CSV contient aussi le BTC et un contrôle sur le dernier vendredi. On repart de 100 sur chacune des trois périodes, du 01/01/2020 au 20/12/2026, du 01/01/2020 au 30/11/2025 et du 01/12/2025 au 20/12/2026. Ce découpage rétrospectif sert à vérifier si les constats se maintiennent. On ne peut pas en déduire une validation indépendante.

| Scénario | Valeur de `exposure` | Règle sur la journée détenue |
|---|---|---|
| `cal_semaine` | `days_only` | BTC sauf le jeudi et le dimanche. |
| `cal_semaine_mom` | `weekday` | Même calendrier, une moitié par horizon de momentum favorable. |
| `cal_weekend` | `weekend` | BTC le samedi si le momentum est positif, le dimanche s’il est négatif. |
| `cal_rotation` | `rotation` | BTC du dimanche au mercredi, réserve le jeudi, altcoins le vendredi et le samedi, avec des fractions selon le jour. |
| `cal_fin_mois` | `turn_of_month` | Moyenne de quatre règles autour du changement de mois. |
| `cal_saison` | `month_of_year` | Combinaison des mois de début ou de fin de trimestre et d’année avec le momentum. |
| `cal_expiration` | `fourth_friday` | Fenêtres autour du quatrième vendredi. |
| `cal_fomc` | `fomc` | Un sixième en BTC et cinq sixièmes dans les autres actifs le jour de la décision ordinaire de la Fed. |
| `cal_mix` | `calendar_mix` | Un septième du capital pour chacune de sept règles calendaires. |
| `mvrv_ema` | `mvrv_trend` | BTC selon les deux groupes de moyennes du MVRV. |
| `mvrv_zscore` | `mvrv_zscore` | MVRV centré et réduit sur 365 jours. Part de 143 couples de seuils en position acheteuse. |
| `cal_dernier` | `last_friday` | Contrôle du quatrième vendredi en le remplaçant par le dernier. |

La rotation, les réunions de la Fed et le mélange demandent `n="all"`, `weighting="equal"`, aucun plafond, le BTC et au moins un autre actif admissible. Les trois scénarios réservent une part distincte au BTC. Le reste de la poche risquée est équipondéré. La rotation et le mélange excluent ETH de l’univers. Les huit autres essais et le contrôle alternent entre BTC et USDT.

Le brut annualisé recompose chaque rendement avant les frais du soir. La rotation passe de 88,02 % bruts à 47,40 % nets par an. Le quatrième vendredi donne −2,21 % nets et le dernier −2,39 %. Le [calendrier de Deribit](https://support.deribit.com/hc/en-us/articles/25944688876957-Contract-Introduction-Policy) motive ce contrôle. Il n’y a aucune position en options. Les [réunions ordinaires de la Fed](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) sont consignées dans [trials.py](crypto_backtest/trials.py), en excluant [les annonces d’urgence de mars 2020](https://www.federalreserve.gov/monetarypolicy/fomcminutes20200315.htm). La grille de seuils, les jours choisis et les onze comparaisons augmentent le risque de retenir par hasard une règle favorable.

### Pourquoi l’indice baisse-t-il en 2026 ?

Sur la [période commune](resultats/comparaison.csv), du 1er janvier au 20 décembre 2026 **sans frais**, les 18 actifs reculent. Le BTC perd 47,72 % et l’indice plafonné à 30 % perd 48,26 %. BTC et ETH expliquent ensemble 28,33 points de la baisse de l’indice. On peut le retrouver dans [l’attribution par actif](resultats/attribution_2026.csv).

Les scénarios `marche_libre`, `marche` et `marche_egal` retiennent les mêmes huit actifs. Le nombre effectif `1 / sum(w**2)` mesure la concentration à chaque date de sélection. Quand une réserve existe, on ramène les poids des seules cryptos à 100 % et on écarte les cibles entièrement en réserve. En moyenne, on obtient 1,80 sans plafond, 4,54 avec plafond et 8 à poids égaux. Le plafond améliore la répartition des poids, sans garantir une baisse de volatilité.

### Limites

L’univers contient uniquement des actifs encore cotés le 22 décembre 2026. La règle des 31 clôtures exclut les entrées prématurées. Les actifs disparus restent absents et les catégories historiques ne sont pas reconstituées. Ce biais de survivance peut gonfler les résultats. Les capitalisations et les prix peuvent aussi être révisés. Les ordres sont exécutés théoriquement à la clôture, avec des quantités divisibles, sans glissement de prix, carnet d’ordres ni variation du cours de l’USDT contre le dollar.

## Données, méthodes et édition du rapport

- CoinGecko documente [les paires](https://docs.coingecko.com/reference/exchanges-id-tickers), [les thèmes](https://docs.coingecko.com/reference/coins-categories-list), [les marchés](https://docs.coingecko.com/reference/coins-markets) et [les historiques](https://docs.coingecko.com/reference/coins-id-market-chart).
- Binance fournit les [bougies spot](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints) et [les archives publiques](https://github.com/binance/binance-public-data). Les [30 archives contrôlées](resultats/controle_archives.csv) concordent sur 815 clôtures. Un [second contrôle](resultats/controle_prix.csv) rapproche BTC et ETH des prix en USD de CoinGecko.
- Les conventions s’appuient sur [W. Sharpe](https://web.stanford.edu/~wfsharpe/art/sr/SR.htm), [M. Faber](https://mebfaber.com/2017/12/13/episode-86-quantitative-approach-tactical-asset-allocation/) pour l’idée de tendance longue et [M. Ammann et al.](https://www.sebastianstoeckl.com/publications/wp2022_liebi_survivorship/) pour les effets des radiations. Les 10 points de base sont une hypothèse de simulation commune aux stratégies longues.
- La police [Inter](https://rsms.me/inter/) est fournie avec sa [licence](interface/static/LICENSE-Inter.txt).

Les deux PDF sont prêts à lire. Les sources sont [main.tex](documentation/main.tex) et [bilan.tex](documentation/bilan.tex). Depuis `documentation/`, lancer deux fois `pdflatex main.tex` puis deux fois `pdflatex bilan.tex` avec une distribution LaTeX comprenant le français et TikZ. Copier ensuite `main.pdf` à la racine sous le nom `Documentation.pdf` et `bilan.pdf` dans `resultats/Bilan.pdf`. Les courbes vectorielles sont déjà incluses. Pour les recréer, exécuter `python -m crypto_backtest` à la racine, installer la dépendance facultative `reportlab==4.4.9` et exécuter `python documentation/courbes.py`. Les tableaux du rapport décrivent le jeu de données livré.
