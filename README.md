# Régimes & Portefeuille / Regime & Portfolio

> **[Français](#-français)** · **[English](#-english)**

Plateforme open source d'analyse quantitative combinant détection de régimes de marché par Machine Learning (*zéro look-ahead*), optimisation de portefeuille adaptative multi-moteurs, couverture par options Black-Scholes-Merton, laboratoire de risque extrême (Monte Carlo markovien Student-$t$), explications pédagogiques dynamiques et assistant IA **Gemini** sécurisé côté serveur.

*Open-source quantitative finance platform combining zero-lookahead Machine Learning regime detection, adaptive multi-engine portfolio optimization, Black-Scholes-Merton hedging, Markov Student-$t$ tail-risk simulation, plain-language dynamic guides, and a server-side secured **Gemini** AI assistant.*

---

## 🇫🇷 Français

### Fonctionnalités principales

- **Détection de régimes ML (zéro *look-ahead*)** : ~25 facteurs cross-asset causaux, barrières dynamiques indexées sur la volatilité EWMA (`R0` Haussier, `R1` Neutre / Consolidation, `R2` Stress), fenêtre Walk-Forward expansive purgée (`20j` horizon + `5j` embargo), pondération AFML, calibration en ligne par *Temperature Scaling*, *Live Tail* isolé et importance des facteurs **MDA hors-échantillon**.
- **Optimisation & Méta-moteur Adaptatif** :
  - **Adaptatif (par défaut)** : combine dynamiquement **Black-Litterman ML** (vues pondérées par l'entropie + **Dual Momentum 6–1 mois** avec filtre absolu contre `SHY`), **HRP** et **Min-CVaR** selon la probabilité de stress.
  - **Détecteur de corrélation `SPY / TLT` (63j)** : en choc d'inflation / hausse de taux (`corr > +0,20`), redirige jusqu'à 70 % de `TLT` vers `SHY` (bons du Trésor courts) et `GLD` (or) ; en régime déflationniste, `TLT` joue pleinement son rôle d'amortisseur.
  - Comparaison complète de 6 moteurs (`Adaptatif`, `HRP`, `BL-ML`, `Min-CVaR`, `ERC`, `Markowitz LW+L2`) avec *Volatility Targeting* continu.
- **Backtest institutionnel causal** : rebalancement strict ($\le t-1$), zone morte L1 $< 4\%$, drift exact des poids, frictions paramétrables (frais + slippage) et validation statistique **PSR / DSR** (*Deflated Sharpe Ratio*).
- **Options BSM-Skew & Laboratoire de Risque Extrême** : couverture Put OTM auto-financée (dividende continu $q$ + skew implicite), Grecques, simulation Monte Carlo markovienne Student-$t$ (3 000 trajectoires × 63 séances), décomposition d'Euler de la CVaR 95 % et 4 chocs macro.
- **Pédagogie & Assistant IA Gemini sécurisé** :
  - Bloc **« Comprendre cette page simplement »** dynamique en bas de chaque vue.
  - Onglet latéral droit relié à l'API Gemini Interactions (`v1`) avec contexte quantitatif temps réel, repli automatique sur surcharge, **plafond journalier persistant (100 req/jour)** dans SQLite, clé strictement côté serveur (jamais exposée au navigateur), masquage des secrets dans les logs, CORS strict et rendu frontend 100 % anti-XSS (zéro `innerHTML`).

### Architecture du projet

```text
api/        Serveur ASGI Starlette, client Gemini Interactions v1 et couche de sécurité
db/         Cache local SQLite (prix marché, runs DSR et quota journalier persistant)
quant/      Features causales, ML Walk-Forward, 6 optimiseurs, backtest, BSM et Risk Lab
static/     Interface HTML5 / CSS3 / JS vanilla bilingue (FR/EN) + Plotly servi localement
secrets/    Modèles de configuration locale (la vraie clé est ignorée par .gitignore)
tests/      Suite automatisée (35 tests : mathématiques quantitatives & cybersécurité)
```

### Démarrage rapide en local

```bash
pip install -r requirements.txt
cp secrets/gemini_key.example.env secrets/gemini_key.env
# ouvrez secrets/gemini_key.env et collez votre cle GEMINI_API_KEY (fichier bloque par .gitignore)
python3 run.py
```

Ouvrez ensuite `http://127.0.0.1:8000` dans votre navigateur.

### Déploiement gratuit sur Render (sans carte bancaire)

1. Poussez ce dépôt sur GitHub (`.gitignore` exclut automatiquement `secrets/gemini_key.env` et `data/*.db`).
2. Sur [render.com](https://render.com), cliquez sur **New + → Blueprint** et sélectionnez votre dépôt.
3. Le fichier `render.yaml` configure automatiquement Python 3.12, le plan **Free**, l'origine HTTPS (`RENDER_EXTERNAL_URL`), le plafond `100` requêtes/jour et `APP_MAX_CONCURRENT_RUNS=1` pour rester largement sous 512 Mo de RAM.
4. Saisissez uniquement votre variable secrète `GEMINI_API_KEY` lorsque Render vous la demande, puis déployez.

### Tests

```bash
python3 -m unittest discover -s tests -v
```

> **Avertissement (AMF / SEC)** : projet strictement analytique et pédagogique. Ne constitue pas un conseil en investissement.

---

## 🇬🇧 English

### Key Features

- **Zero-Lookahead ML Regime Detection**: ~25 causal cross-asset features, EWMA volatility-scaled triple barriers (`R0` Bullish Expansion, `R1` Neutral / Consolidation, `R2` Stress / Sell-off), expanding purged Walk-Forward (`20d` horizon + `5d` embargo), AFML sample uniqueness weighting, online causal *Temperature Scaling*, isolated *Live Tail*, and out-of-sample permutation **MDA** feature importance.
- **Adaptive Multi-Engine Portfolio Optimization**:
  - **Adaptive Meta-Engine (default)**: dynamically blends **Black-Litterman ML** (entropy-weighted views + **6–1m Dual Momentum** with an absolute hurdle vs. `SHY`), **HRP**, and **Min-CVaR** based on calibrated stress probability.
  - **63-Day `SPY / TLT` Correlation Guard**: during inflation/rate shocks (`corr > +0.20`), shifts up to 70% of `TLT` weight into `SHY` (short Treasuries) and `GLD` (gold); during deflationary regimes, `TLT` remains active as a hedge.
  - Side-by-side comparison across 6 optimizers (`Adaptive`, `HRP`, `BL-ML`, `Min-CVaR`, `ERC`, `L2 Markowitz`) with continuous *Volatility Targeting*.
- **Causal Institutional Backtest**: strict `<= t-1` rebalancing, 4% L1 no-trade zone, exact daily weight drift, configurable transaction fees & slippage, and **PSR / DSR** (*Deflated Sharpe Ratio*) multiple-testing validation.
- **BSM-Skew Options & Tail-Risk Lab**: self-financed OTM Put hedging (continuous dividend yield $q$ + implied skew), Greeks, 3,000-path 63-day Markov Student-$t$ Monte Carlo simulation, Euler CVaR 95% attribution, and 4 macro stress scenarios.
- **Plain-Language Guides & Secured Gemini AI Assistant**:
  - Dynamic **"Understand This Page Simply"** panel at the bottom of every tab.
  - Docked right-side drawer powered by the Gemini Interactions API (`v1`) grounded in live server-side run metrics, automatic failover on transient `503` load spikes, **persistent 100 req/day quota** in SQLite, server-only API key isolation, automatic log secret scrubbing, strict CORS/CSRF headers, and 100% pure-DOM anti-XSS rendering (zero `innerHTML`).

### Project Layout

```text
api/        Starlette ASGI backend, Gemini Interactions v1 client, and security middleware
db/         Lightweight SQLite cache (market prices, DSR runs, persistent daily API quota)
quant/      Causal features, purged Walk-Forward ML, 6 optimizers, backtest, BSM & Risk Lab
static/     Bilingual (FR/EN) HTML5 / CSS3 / vanilla JS interface + locally served Plotly.js
secrets/    Local secret templates (actual API key file is blocked by .gitignore)
tests/      Automated test suite (35 tests covering quantitative invariants & AppSec)
```

### Local Quick Start

```bash
pip install -r requirements.txt
cp secrets/gemini_key.example.env secrets/gemini_key.env
# open secrets/gemini_key.env and paste your GEMINI_API_KEY (ignored by .gitignore)
python3 run.py
```

Then open `http://127.0.0.1:8000` in your browser.

### Free Deployment on Render (No Credit Card Required)

1. Push this repository to GitHub (`.gitignore` automatically excludes `secrets/gemini_key.env` and `data/*.db`).
2. On [render.com](https://render.com), click **New + → Blueprint** and connect your GitHub repository.
3. `render.yaml` automatically configures Python 3.12, the **Free** plan, strict HTTPS origin detection (`RENDER_EXTERNAL_URL`), the `100` req/day global cap, and `APP_MAX_CONCURRENT_RUNS=1` to stay comfortably below 512 MB RAM.
4. Enter only your private `GEMINI_API_KEY` when prompted by Render and click **Apply**.

### Running Tests

```bash
python3 -m unittest discover -s tests -v
```

> **Disclaimer (SEC / AMF)**: strictly analytical and educational open-source project. Not investment advice.
