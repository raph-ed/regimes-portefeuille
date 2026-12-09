# collecte les prix multi-actifs avec cache sqlite et simulateur markov student-t
import datetime
import logging
import numpy as np
import pandas as pd
import yfinance as yf

from db.repository import QuantRepository
from quant.math_utils import sample_student_t_shocks

logger = logging.getLogger("quant.data")

DEFAULT_UNIVERSE = ["SPY", "QQQ", "EZU", "VGK", "GLD", "TLT", "SHY"]

ASSET_CLASSES = {
    "SPY": "US Equity",
    "QQQ": "US Tech",
    "EZU": "EU Equity",
    "VGK": "Europe Equity",
    "GLD": "Gold",
    "TLT": "US Long Bonds",
    "SHY": "US Short Treasury",
}

DEFENSIVE_SYMBOLS = {"GLD", "TLT", "SHY", "IEF", "AGG", "BND", "SGOV", "BIL"}


# genere des series multi-actifs realistes a 3 regimes avec queues epaisses student-t et levier vix
def generate_markov_student_t(
    tickers: list[str], fetch_start: datetime.date, end_dt: datetime.date, seed: int = 42
) -> tuple[pd.DataFrame, bool]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start=fetch_start, end=end_dt)
    n = len(dates)

    # matrice de transition realiste avec persistance elevee des regimes
    trans = np.array([
        [0.972, 0.022, 0.006],
        [0.032, 0.946, 0.022],
        [0.020, 0.055, 0.925],
    ])
    states = np.zeros(n, dtype=int)
    for t in range(1, n):
        states[t] = rng.choice(3, p=trans[states[t - 1]])

    # parametres journaliers par regime (bull, neutre, crise)
    spy_mu = {0: 0.00062, 1: 0.00012, 2: -0.00190}
    spy_vol = {0: 0.0078, 1: 0.0110, 2: 0.0245}
    df_nu = {0: 11.0, 1: 7.0, 2: 4.5}

    symbols = list(dict.fromkeys(["SPY"] + [t for t in tickers if t != "^VIX"]))
    k = len(symbols)
    rets = np.zeros((n, k))

    # construit une matrice de chocs correles adaptee au regime courant
    for regime in (0, 1, 2):
        idx = np.where(states == regime)[0]
        if len(idx) == 0:
            continue
        mu_vec = np.zeros(k)
        vol_vec = np.zeros(k)
        betas = np.zeros(k)
        for j, sym in enumerate(symbols):
            if sym == "SPY":
                mu_vec[j], vol_vec[j], betas[j] = spy_mu[regime], spy_vol[regime], 1.0
            elif sym == "QQQ":
                mu_vec[j], vol_vec[j], betas[j] = spy_mu[regime] * 1.18, spy_vol[regime] * 1.24, 0.88 if regime < 2 else 0.94
            elif sym in ("EZU", "VGK"):
                mu_vec[j], vol_vec[j], betas[j] = spy_mu[regime] * 0.85, spy_vol[regime] * 1.08, 0.78 if regime < 2 else 0.89
            elif sym == "TLT":
                mu_vec[j] = 0.00005 if regime == 0 else (0.00015 if regime == 1 else 0.00065)
                vol_vec[j] = 0.0078 if regime < 2 else 0.0115
                betas[j] = -0.28 if regime < 2 else -0.52
            elif sym == "GLD":
                mu_vec[j] = 0.00022 if regime == 0 else (0.00020 if regime == 1 else 0.00045)
                vol_vec[j] = 0.0082 if regime < 2 else 0.0110
                betas[j] = 0.05 if regime < 2 else -0.22
            elif sym == "SHY":
                mu_vec[j], vol_vec[j], betas[j] = 0.00014, 0.0012, -0.08
            else:
                mu_vec[j], vol_vec[j], betas[j] = spy_mu[regime] * 0.9, spy_vol[regime] * 1.1, 0.72 if regime < 2 else 0.86

        # assemble la matrice de correlation positive definie via facteur commun spy
        corr = np.outer(betas, betas)
        np.fill_diagonal(corr, 1.0)
        corr = 0.96 * corr + 0.04 * np.eye(k)
        cov = np.outer(vol_vec, vol_vec) * corr
        chol = np.linalg.cholesky(cov)

        rets[idx] = sample_student_t_shocks(rng, mu_vec, chol, df_nu[regime], len(idx))

    # convertit les rendements en trajectoires de prix realistes
    base_prices = {"SPY": 390.0, "QQQ": 310.0, "EZU": 44.0, "VGK": 58.0, "GLD": 175.0, "TLT": 102.0, "SHY": 82.0}
    data = {}
    for j, sym in enumerate(symbols):
        p0 = base_prices.get(sym, 100.0)
        data[sym] = p0 * np.exp(np.cumsum(rets[:, j]))

    # simule le vix par processus ornstein-uhlenbeck logarithmique couple aux chocs spy
    vix = np.zeros(n)
    vix_target = {0: 13.8, 1: 18.8, 2: 31.5}
    vix[0] = vix_target[states[0]]
    spy_z = (rets[:, 0] - np.mean(rets[:, 0])) / max(np.std(rets[:, 0]), 1e-6)
    for t in range(1, n):
        kappa = 0.075
        theta = np.log(vix_target[states[t]])
        shock = -0.75 * spy_z[t] + np.sqrt(1.0 - 0.75 ** 2) * rng.standard_normal()
        lv = np.log(vix[t - 1]) + kappa * (theta - np.log(vix[t - 1])) + 0.055 * shock
        vix[t] = float(np.clip(np.exp(lv), 10.2, 68.0))
    data["^VIX"] = vix

    return pd.DataFrame(data, index=dates), True


# charge les prix multi-actifs avec buffer de 950 jours calendaires et cache sqlite sans bfill
def load_multi_asset_data(
    tickers: list[str],
    start_date: datetime.date,
    repo: QuantRepository,
    end_date: datetime.date | None = None,
    force_demo: bool = False,
    force_refresh: bool = False,
) -> tuple[pd.DataFrame, bool]:
    today = datetime.date.today()
    start_dt = start_date.date() if isinstance(start_date, datetime.datetime) else start_date
    start_dt = min(start_dt, today - datetime.timedelta(days=90))
    end_dt = today if end_date is None else min(end_date, today)

    # reserve 950 jours calendaires (~650 jours ouvres) pour sma200 + fenetre initiale + purge
    fetch_start = start_dt - datetime.timedelta(days=950)
    all_symbols = list(dict.fromkeys([t.strip().upper() for t in tickers if t.strip()] + ["SPY", "^VIX"]))

    if not force_demo:
        # tente d'abord le cache sqlite si les donnees couvrent deja la fenetre demandee
        if not force_refresh:
            cached = repo.load_cached_prices(
                all_symbols,
                fetch_start.strftime("%Y-%m-%d"),
                end_dt.strftime("%Y-%m-%d"),
                source="yfinance",
            )
            has_all = all(s in cached.columns for s in all_symbols)
            if has_all and len(cached) >= 420:
                last_cached = cached.index[-1].date()
                first_cached = cached.index[0].date()
                if (end_dt - last_cached).days <= 4 and (first_cached - fetch_start).days <= 20:
                    df_clean = cached.ffill()
                    if "SPY" in df_clean.columns and df_clean["SPY"].notna().sum() >= 420:
                        return df_clean, False

        # telecharge depuis yahoo finance et met a jour le cache sqlite
        try:
            yf_end = end_dt + datetime.timedelta(days=1)
            raw = yf.download(
                all_symbols,
                start=fetch_start.strftime("%Y-%m-%d"),
                end=yf_end.strftime("%Y-%m-%d"),
                auto_adjust=True,
                progress=False,
                timeout=8,
            )
            if raw is None or raw.empty:
                raise ValueError("aucune donnee recue de yfinance")

            if isinstance(raw.columns, pd.MultiIndex):
                df = raw["Close"].copy() if "Close" in raw.columns.get_level_values(0) else raw.xs(raw.columns.levels[0][0], axis=1, level=0).copy()
            else:
                df = raw.copy()

            df.index = pd.to_datetime(df.index).tz_localize(None)
            df = df[df.index.date <= today].sort_index()
            # propage uniquement vers l'avant pour eviter toute fuite du futur vers le passe
            df = df.ffill()

            if "SPY" not in df.columns or df["SPY"].dropna().shape[0] < 380:
                raise ValueError("historique spy insuffisant")

            # reconstruit un proxy de volatilite implicite si le vix manque
            if "^VIX" not in df.columns or df["^VIX"].isna().all():
                realized = df["SPY"].pct_change().rolling(21, min_periods=10).std() * np.sqrt(252.0) * 100.0
                df["^VIX"] = (realized * 1.15).ffill().fillna(16.0)
            else:
                df["^VIX"] = df["^VIX"].ffill()

            repo.upsert_prices(df, source="yfinance")
            return df, False
        except Exception as exc:
            logger.warning("bascule markov sim suite echec yfinance : %s", exc)

    # bascule vers le simulateur markov student-t en mode demo ou si yahoo finance echoue
    df_sim, _ = generate_markov_student_t(all_symbols, fetch_start, end_dt)
    repo.upsert_prices(df_sim, source="synthetic")
    return df_sim, True
