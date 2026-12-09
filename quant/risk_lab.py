# laboratoire de risque de queue : monte carlo markovien student-t, euler cvar et stress macro
import numpy as np
import pandas as pd

from quant.data import DEFENSIVE_SYMBOLS
from quant.math_utils import (
    compute_var_cvar,
    euler_cvar_decomposition,
    normalize_weights,
    sample_student_t_shocks,
)
from quant.options import BlackScholesMerton, TRADING_DAYS
from quant.portfolio import ledoit_wolf_cov


# estime les parametres (moyenne, cholesky ledoit-wolf, degres de liberte student-t) par regime
def _estimate_regime_distributions(returns: pd.DataFrame, regimes: pd.Series) -> dict:
    vals = returns.dropna()
    reg_aligned = regimes.reindex(vals.index).fillna(1).astype(int)
    n_assets = vals.shape[1]
    full_cov_d = ledoit_wolf_cov(vals) / TRADING_DAYS
    full_mu_d = vals.mean().values

    params = {}
    for k in (0, 1, 2):
        sub = vals.loc[reg_aligned == k]
        if len(sub) >= 25:
            cov_d = ledoit_wolf_cov(sub) / TRADING_DAYS
            mu_d = 0.65 * sub.mean().values + 0.35 * full_mu_d
            # estime le degre de liberte student-t depuis l'exces de kurtosis moyen
            ex_kurt = float(np.nanmedian(sub.kurt().values))
            nu = float(np.clip(4.0 + 6.0 / max(ex_kurt, 0.35), 3.8, 22.0))
        else:
            scale_map = {0: 0.85, 1: 1.0, 2: 1.65}[k]
            shift_map = {0: 0.0003, 1: 0.0, 2: -0.0012}[k]
            cov_d = full_cov_d * (scale_map ** 2)
            mu_d = full_mu_d + shift_map
            nu = {0: 11.0, 1: 7.0, 2: 4.5}[k]

        cov_d = 0.5 * (cov_d + cov_d.T) + np.eye(n_assets) * 1e-8
        chol = np.linalg.cholesky(cov_d)
        params[k] = {"mu": mu_d, "chol": chol, "nu": nu}
    return params


# simule 3000 trajectoires markoviennes student-t sur 63 jours avec dynamique vix et couverture put
def run_tail_risk_lab(
    returns: pd.DataFrame,
    regimes: pd.Series,
    current_probs: np.ndarray,
    transition_matrix: list[list[float]],
    weights: np.ndarray,
    last_spot: float,
    last_vix: float,
    otm_pct: float = 0.05,
    horizon_days: int = 63,
    n_sims: int = 3000,
    r: float = 0.03,
    q: float = 0.014,
) -> dict:
    rng = np.random.default_rng(2026)
    symbols = list(returns.columns)
    n_assets = len(symbols)
    w = normalize_weights(weights)
    p_init = normalize_weights(current_probs)
    trans = np.asarray(transition_matrix, dtype=float)
    trans = trans / trans.sum(axis=1, keepdims=True)
    cdf_trans = np.cumsum(trans, axis=1)

    reg_params = _estimate_regime_distributions(returns, regimes)

    # propage la chaine de markov sur m trajectoires x h jours
    states = np.zeros((n_sims, horizon_days), dtype=int)
    u0 = rng.random(n_sims)
    cdf0 = np.cumsum(p_init)
    states[:, 0] = np.searchsorted(cdf0, u0).clip(0, 2)
    for h in range(1, horizon_days):
        u = rng.random(n_sims)
        prev_cdfs = cdf_trans[states[:, h - 1]]
        states[:, h] = (u[:, None] > prev_cdfs).sum(axis=1).clip(0, 2)

    # tire les rendements multi-actifs student-t conditionnels au regime de chaque jour
    sim_rets = np.zeros((n_sims, horizon_days, n_assets), dtype=float)
    for k in (0, 1, 2):
        mask = states == k
        cnt = int(np.sum(mask))
        if cnt == 0:
            continue
        p_k = reg_params[k]
        draws = sample_student_t_shocks(rng, p_k["mu"], p_k["chol"], p_k["nu"], cnt)
        sim_rets[mask] = np.clip(draws, -0.35, 0.35)

    # calcule la richesse quotidienne du portefeuille nu et la part actions exposee au put
    port_daily = np.tensordot(sim_rets, w, axes=([2], [0]))
    wealth_unhedged = np.ones((n_sims, horizon_days + 1), dtype=float) * 100.0
    wealth_unhedged[:, 1:] = 100.0 * np.cumprod(1.0 + port_daily, axis=1)

    eq_indices = [i for i, s in enumerate(symbols) if s not in DEFENSIVE_SYMBOLS]
    eq_share = float(np.sum(w[eq_indices])) if eq_indices else 1.0
    spy_idx = symbols.index("SPY") if "SPY" in symbols else 0
    spy_paths = last_spot * np.cumprod(1.0 + sim_rets[:, :, spy_idx], axis=1)

    # estime le cout auto-finance d'un put protecteur trimestriel sur l'exposition actions
    t_h = horizon_days / TRADING_DAYS
    strike = last_spot * (1.0 - otm_pct)
    atm_v = max(last_vix / 100.0, 0.12)
    put_px0 = BlackScholesMerton.put_price(last_spot, strike, t_h, r, atm_v, q=q, use_skew=True)
    cost_frac = eq_share * (put_px0 / max(last_spot, 1e-6)) * (1.0 + 0.015 + 0.04 * atm_v)

    # reevalue le portefeuille couvert le long de la trajectoire (valeur intrinseque + temps approx)
    wealth_hedged = wealth_unhedged * (1.0 - cost_frac)
    vix_targets = np.array([0.14, 0.19, 0.32])
    for h in range(1, horizon_days + 1):
        t_rem = max((horizon_days - h) / TRADING_DAYS, 0.0)
        s_vec = spy_paths[:, h - 1]
        intrinsic = np.maximum(strike - s_vec, 0.0)
        if t_rem > 0.0:
            # ajoute la valeur temps rapide basee sur la volatilite du regime courant
            sig_vec = np.maximum(vix_targets[states[:, h - 1]], atm_v * 0.85)
            moneyness = np.maximum((strike - s_vec) / strike, -0.3)
            time_val = 0.38 * strike * sig_vec * np.sqrt(t_rem) * np.exp(-8.0 * (moneyness ** 2))
            put_val = np.maximum(intrinsic, intrinsic * 0.5 + time_val)
        else:
            put_val = intrinsic
        wealth_hedged[:, h] += 100.0 * eq_share * (put_val / max(last_spot, 1e-6))

    # calcule les percentiles du fan chart (p5, p25, p50, p75, p95)
    pct_keys = [5, 25, 50, 75, 95]
    fan_unhedged = {f"p{q_p}": [round(float(v), 2) for v in np.percentile(wealth_unhedged, q_p, axis=0)] for q_p in pct_keys}
    fan_hedged = {f"p{q_p}": [round(float(v), 2) for v in np.percentile(wealth_hedged, q_p, axis=0)] for q_p in pct_keys}

    # extrait les metriques de queue var / cvar a horizon h
    term_ret_u = (wealth_unhedged[:, -1] / 100.0 - 1.0) * 100.0
    term_ret_h = (wealth_hedged[:, -1] / 100.0 - 1.0) * 100.0
    var95_u, cvar95_u = compute_var_cvar(-term_ret_u, 0.95)
    var99_u, cvar99_u = compute_var_cvar(-term_ret_u, 0.99)
    var95_h, cvar95_h = compute_var_cvar(-term_ret_h, 0.95)
    _, cvar99_h = compute_var_cvar(-term_ret_h, 0.99)

    ann_prem_pct = cost_frac * (TRADING_DAYS / horizon_days) * 100.0
    her_99 = (cvar99_u - cvar99_h) / max(ann_prem_pct, 0.10)

    # decompose exactement la cvar 95% par actif selon le theoreme d'euler (tasche 2000)
    asset_cum_rets = np.prod(1.0 + sim_rets, axis=1) - 1.0
    mcvar, ccvar, cvar_shares = euler_cvar_decomposition(w, asset_cum_rets, alpha=0.95)

    euler_cvar = [
        {
            "symbol": sym,
            "weight_pct": round(float(w[i]) * 100.0, 2),
            "marginal_cvar_pct": round(float(mcvar[i]) * 100.0, 2),
            "component_cvar_pct": round(float(ccvar[i]) * 100.0, 2),
            "cvar_share_pct": round(float(cvar_shares[i]) * 100.0, 2),
        }
        for i, sym in enumerate(symbols)
    ]

    # prepare l'histogramme des rendements terminaux pour le graphique de distribution
    hist_edges = np.linspace(float(np.percentile(term_ret_u, 1)), float(np.percentile(term_ret_u, 99)), 29)
    cnt_u, _ = np.histogram(term_ret_u, bins=hist_edges, density=True)
    cnt_h, _ = np.histogram(term_ret_h, bins=hist_edges, density=True)
    centers = 0.5 * (hist_edges[:-1] + hist_edges[1:])

    # evalue quatre scenarios de stress macro parametriques (nu vs couvert put bsm-skew)
    macro_specs = [
        {"id": "systemic_crash", "horizon_days": 21, "eq": -0.22, "tlt": 0.08, "gld": 0.05, "shy": 0.004, "vix_add": 24.0},
        {"id": "rate_inflation_2022", "horizon_days": 42, "eq": -0.18, "tlt": -0.20, "gld": -0.02, "shy": -0.015, "vix_add": 12.0},
        {"id": "flash_crash_5d", "horizon_days": 5, "eq": -0.12, "tlt": 0.03, "gld": 0.02, "shy": 0.001, "vix_add": 20.0},
        {"id": "reflation_rally", "horizon_days": 42, "eq": 0.14, "tlt": -0.06, "gld": 0.03, "shy": 0.005, "vix_add": -4.0},
    ]
    macro_results = []
    put_30d_px = BlackScholesMerton.put_price(last_spot, strike, 30.0 / TRADING_DAYS, r, atm_v, q=q, use_skew=True)
    put_30d_cost = eq_share * (put_30d_px / max(last_spot, 1e-6))

    for sc in macro_specs:
        shock_vec = np.zeros(n_assets, dtype=float)
        for i, sym in enumerate(symbols):
            if sym == "TLT":
                shock_vec[i] = sc["tlt"]
            elif sym == "GLD":
                shock_vec[i] = sc["gld"]
            elif sym == "SHY":
                shock_vec[i] = sc["shy"]
            elif sym == "QQQ":
                shock_vec[i] = sc["eq"] * 1.18
            elif sym in ("EZU", "VGK"):
                shock_vec[i] = sc["eq"] * 0.92
            else:
                shock_vec[i] = sc["eq"]

        u_pnl = float(np.dot(w, shock_vec)) * 100.0
        s_shock = last_spot * (1.0 + sc["eq"])
        v_shock = np.clip(atm_v + sc["vix_add"] / 100.0, 0.10, 1.20)
        t_rem_sc = max((30.0 - sc["horizon_days"]) / TRADING_DAYS, 0.0)
        put_new = BlackScholesMerton.put_price(s_shock, strike, t_rem_sc, r, v_shock, q=q, use_skew=True)
        h_pnl = ((1.0 - put_30d_cost) * (1.0 + u_pnl / 100.0) + eq_share * (put_new / max(last_spot, 1e-6)) - 1.0) * 100.0

        macro_results.append({
            "id": sc["id"],
            "horizon_days": sc["horizon_days"],
            "equity_shock_pct": round(sc["eq"] * 100.0, 1),
            "vix_delta": round(sc["vix_add"], 1),
            "unhedged_pct": round(u_pnl, 2),
            "hedged_pct": round(h_pnl, 2),
            "protection_pct": round(h_pnl - u_pnl, 2),
        })

    return {
        "horizon_days": horizon_days,
        "n_sims": n_sims,
        "days_axis": list(range(horizon_days + 1)),
        "fan_unhedged": fan_unhedged,
        "fan_hedged": fan_hedged,
        "distribution": {
            "bins_pct": [round(float(x), 2) for x in centers],
            "density_unhedged": [round(float(v), 5) for v in cnt_u],
            "density_hedged": [round(float(v), 5) for v in cnt_h],
        },
        "mc_summary": {
            "var_95_unhedged": round(var95_u, 2),
            "cvar_95_unhedged": round(cvar95_u, 2),
            "var_99_unhedged": round(var99_u, 2),
            "cvar_99_unhedged": round(cvar99_u, 2),
            "var_95_hedged": round(var95_h, 2),
            "cvar_95_hedged": round(cvar95_h, 2),
            "cvar_99_hedged": round(cvar99_h, 2),
            "median_unhedged_pct": round(float(np.median(term_ret_u)), 2),
            "median_hedged_pct": round(float(np.median(term_ret_h)), 2),
            "prob_dd_10_unhedged": round(float(np.mean(term_ret_u < -10.0)) * 100.0, 1),
            "prob_dd_10_hedged": round(float(np.mean(term_ret_h < -10.0)) * 100.0, 1),
            "ann_hedge_cost_pct": round(ann_prem_pct, 2),
            "hedge_efficiency_99": round(float(her_99), 2),
        },
        "euler_cvar": euler_cvar,
        "macro_scenarios": macro_results,
    }
