# optimise le portefeuille via hrp, black-litterman ml, min-cvar, erc et markowitz robuste
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.optimize import linprog, minimize
from scipy.spatial.distance import squareform
from sklearn.covariance import LedoitWolf

from quant.data import DEFENSIVE_SYMBOLS
from quant.math_utils import (
    cov_to_corr,
    euler_cvar_decomposition,
    normalize_weights,
    normalized_entropy,
    shrunk_expected_returns,
)

OPTIMIZER_KEYS = ["adaptive", "hrp", "bl_ml", "min_cvar", "erc", "markowitz"]


# mesure la correlation causale 63j entre actions (spy) et obligations longues (tlt)
def compute_stock_bond_regime(returns: pd.DataFrame, window: int = 63) -> tuple[float | None, str]:
    if "SPY" not in returns.columns or "TLT" not in returns.columns:
        return None, "neutral"
    pair = returns[["SPY", "TLT"]].dropna().iloc[-window:]
    if len(pair) < 20:
        return None, "neutral"
    corr_val = float(pair["SPY"].corr(pair["TLT"]))
    if not np.isfinite(corr_val):
        return None, "neutral"
    mode = "inflation_shock" if corr_val > 0.20 else "deflation_hedge"
    return round(corr_val, 3), mode


# bascule une partie de tlt vers shy et gld quand la correlation actions/obligations devient positive
def apply_stock_bond_protection(
    weights: np.ndarray, symbols: list[str], sb_corr: float | None, max_weight: float = 0.35
) -> np.ndarray:
    if sb_corr is None or sb_corr <= 0.20 or "TLT" not in symbols:
        return project_bounded_simplex(weights, max_weight)
    safe_alt = [symbols.index(s) for s in ("SHY", "GLD") if s in symbols]
    if not safe_alt:
        return project_bounded_simplex(weights, max_weight)
    w = np.asarray(weights, dtype=float).copy()
    tlt_i = symbols.index("TLT")
    # transfere jusqu'a 70% de tlt vers les refuges anti-inflation selon l'intensite de la correlation
    shift_ratio = float(np.clip((sb_corr - 0.20) / 0.35, 0.25, 0.70))
    shifted = w[tlt_i] * shift_ratio
    w[tlt_i] -= shifted
    for idx in safe_alt:
        w[idx] += shifted / len(safe_alt)
    return project_bounded_simplex(w, max_weight)


# calcule les poids de melange du meta-moteur adaptatif selon le regime et l'entropie ml
def compute_adaptive_blend_weights(regime_probs: np.ndarray) -> dict[str, float]:
    p = normalize_weights(regime_probs)
    ent = float(normalized_entropy(p))
    raw_bl = 0.85 * p[0] * (1.0 - 0.45 * ent) + 0.08
    raw_hrp = 0.55 * p[1] + 0.35 * ent + 0.10
    raw_cvar = 0.90 * p[2] + 0.08
    tot = raw_bl + raw_hrp + raw_cvar
    return {
        "bl_ml": round(float(raw_bl / tot), 3),
        "hrp": round(float(raw_hrp / tot), 3),
        "min_cvar": round(float(raw_cvar / tot), 3),
    }


# calcule le plafond effectif par actif pour garantir la faisabilite du simplexe
def _weight_cap(n: int, max_weight: float) -> float:
    return max(float(max_weight), 1.0 / n + 1e-4)


# resout un probleme d'optimisation slsqp sur le simplexe borne [0, cap]
def _solve_simplex_slsqp(
    obj,
    w0: np.ndarray,
    cap: float,
    extra_constraints: tuple = (),
    ftol: float | None = None,
) -> tuple[np.ndarray, bool]:
    n = len(w0)
    constraints = ({"type": "eq", "fun": lambda w: np.sum(w) - 1.0}, *extra_constraints)
    options = {"maxiter": 200} if ftol is None else {"ftol": ftol, "maxiter": 200}
    res = minimize(obj, w0, method="SLSQP", bounds=[(0.0, cap)] * n, constraints=constraints, options=options)
    return (res.x if res.success else w0), bool(res.success)


# projette un vecteur de poids sur le simplexe borne [0, max_w] par water-filling exact
def project_bounded_simplex(weights: np.ndarray, max_weight: float) -> np.ndarray:
    n = len(weights)
    if n == 0:
        return np.array([], dtype=float)
    cap = _weight_cap(n, max_weight)
    w = np.maximum(np.asarray(weights, dtype=float), 0.0)
    w = (np.ones(n, dtype=float) / n) if w.sum() <= 0 else (w / w.sum())

    # redistribue iterativement l'excedent au-dessus du plafond aux actifs non satures
    for _ in range(n + 5):
        over = w > cap + 1e-12
        if not np.any(over):
            break
        excess = float(np.sum(w[over] - cap))
        w[over] = cap
        free = ~over
        if not np.any(free):
            break
        free_sum = float(np.sum(w[free]))
        if free_sum > 1e-12:
            w[free] += excess * (w[free] / free_sum)
        else:
            w[free] += excess / float(np.sum(free))
    return w / max(float(w.sum()), 1e-12)


# estime la covariance annualisee par retrecissement ledoit-wolf
def ledoit_wolf_cov(returns: pd.DataFrame) -> np.ndarray:
    clean = returns.dropna()
    n = returns.shape[1]
    if len(clean) < 10:
        return np.eye(n) * 0.04
    lw = LedoitWolf().fit(clean.values)
    cov = lw.covariance_ * 252.0
    return 0.5 * (cov + cov.T) + np.eye(n) * 1e-7


# calcule la contribution marginale et relative de chaque actif a la volatilite (euler)
def compute_vol_risk_contrib(weights: np.ndarray, cov: np.ndarray) -> np.ndarray:
    w = np.asarray(weights, dtype=float)
    port_var = max(float(w @ cov @ w), 1e-12)
    mrc = (cov @ w) / np.sqrt(port_var)
    rc = w * mrc
    return rc / max(float(np.sum(rc)), 1e-12)


# estime la contribution empirique de chaque actif a la cvar 95% historique (euler tasche)
def compute_historical_cvar_contrib(weights: np.ndarray, returns: pd.DataFrame, alpha: float = 0.95) -> np.ndarray:
    w = np.asarray(weights, dtype=float)
    vals = returns.dropna().values
    if len(vals) < 20:
        return w.copy()
    _, _, shares = euler_cvar_decomposition(w, vals, alpha=alpha)
    return shares


# calcule la variance d'un cluster sous ponderation inverse-variance interne
def _cluster_var(cov: np.ndarray, indices: list[int]) -> float:
    sub = cov[np.ix_(indices, indices)]
    ivp = 1.0 / np.maximum(np.diag(sub), 1e-10)
    ivp /= ivp.sum()
    return float(ivp @ sub @ ivp)


# optimise le portefeuille par hierarchical risk parity (lopez de prado) sans inversion de covariance
def optimize_hrp(cov: np.ndarray, max_weight: float = 0.35) -> np.ndarray:
    n = cov.shape[0]
    if n == 1:
        return np.array([1.0])
    if n == 2:
        ivp = 1.0 / np.maximum(np.diag(cov), 1e-10)
        return project_bounded_simplex(ivp / ivp.sum(), max_weight)

    corr = cov_to_corr(cov)
    dist = np.sqrt(np.maximum(0.5 * (1.0 - corr), 0.0))
    np.fill_diagonal(dist, 0.0)

    link = linkage(squareform(dist, checks=False), method="ward")
    order = list(leaves_list(link))

    weights = np.ones(n, dtype=float)
    clusters = [order]
    while clusters:
        next_clusters = []
        for cl in clusters:
            if len(cl) <= 1:
                continue
            split = len(cl) // 2
            left, right = cl[:split], cl[split:]
            v_left = _cluster_var(cov, left)
            v_right = _cluster_var(cov, right)
            alpha = 1.0 - v_left / max(v_left + v_right, 1e-12)
            weights[left] *= alpha
            weights[right] *= (1.0 - alpha)
            if len(left) > 1:
                next_clusters.append(left)
            if len(right) > 1:
                next_clusters.append(right)
        clusters = next_clusters

    return project_bounded_simplex(weights, max_weight)


# optimise le portefeuille a egale contribution au risque (erc / risk parity)
def optimize_erc(cov: np.ndarray, max_weight: float = 0.35) -> np.ndarray:
    n = cov.shape[0]
    w0 = np.ones(n, dtype=float) / n

    def obj(w: np.ndarray) -> float:
        rc = w * (cov @ w)
        target = float(np.sum(rc)) / n
        return float(np.sum((rc - target) ** 2))

    w, _ = _solve_simplex_slsqp(obj, w0, _weight_cap(n, max_weight), ftol=1e-12)
    return project_bounded_simplex(w, max_weight)


# optimise le portefeuille mean-variance robuste avec covariance ledoit-wolf et penalite l2
def optimize_markowitz_robust(
    returns: pd.DataFrame, cov: np.ndarray, max_weight: float = 0.35, risk_free: float = 0.03, l2_reg: float = 0.25
) -> np.ndarray:
    n = cov.shape[0]
    mu = shrunk_expected_returns(returns)
    w_eq = np.ones(n, dtype=float) / n

    def neg_utility(w: np.ndarray) -> float:
        ret = float(w @ mu)
        vol = np.sqrt(max(float(w @ cov @ w), 1e-10))
        sharpe = (ret - risk_free) / vol
        return -sharpe + l2_reg * float(np.sum((w - w_eq) ** 2))

    w, _ = _solve_simplex_slsqp(neg_utility, w_eq, _weight_cap(n, max_weight))
    return project_bounded_simplex(w, max_weight)


# minimise la cvar 95% ponderee par le regime via programme lineaire exact highs
def optimize_min_cvar(
    returns: pd.DataFrame,
    regime_probs: np.ndarray | None = None,
    past_regimes: np.ndarray | None = None,
    max_weight: float = 0.35,
    alpha: float = 0.95,
) -> np.ndarray:
    clean = returns.dropna()
    n_obs, n_assets = clean.shape
    cap = _weight_cap(n_assets, max_weight)
    if n_obs < 30:
        return np.ones(n_assets, dtype=float) / n_assets

    # limite la fenetre a 504 seances recentes pour garder le lp sous 3 millisecondes
    if n_obs > 504:
        clean = clean.iloc[-504:]
        if past_regimes is not None and len(past_regimes) >= n_obs:
            past_regimes = past_regimes[-504:]
        n_obs = len(clean)

    # pondere les scenarios passes par leur proximite au regime ml courant
    if regime_probs is not None and past_regimes is not None and len(past_regimes) == n_obs:
        p = np.asarray(regime_probs, dtype=float)
        scen_w = np.array([0.25 + p[int(r)] if r in (0, 1, 2) else 0.5 for r in past_regimes], dtype=float)
    else:
        scen_w = np.ones(n_obs, dtype=float)
    scen_w /= scen_w.sum()

    # variables de decision : [w_1..w_n, zeta, u_1..u_s]
    r_mat = clean.values
    c = np.zeros(n_assets + 1 + n_obs, dtype=float)
    c[n_assets] = 1.0
    c[n_assets + 1 :] = scen_w / (1.0 - alpha)

    # contrainte -r_s^t w - zeta - u_s <= 0 pour chaque scenario s
    a_ub = np.zeros((n_obs, n_assets + 1 + n_obs), dtype=float)
    a_ub[:, :n_assets] = -r_mat
    a_ub[:, n_assets] = -1.0
    a_ub[np.arange(n_obs), n_assets + 1 + np.arange(n_obs)] = -1.0
    b_ub = np.zeros(n_obs, dtype=float)

    a_eq = np.zeros((1, n_assets + 1 + n_obs), dtype=float)
    a_eq[0, :n_assets] = 1.0
    b_eq = np.array([1.0], dtype=float)

    bounds = [(0.0, cap)] * n_assets + [(None, None)] + [(0.0, None)] * n_obs
    res = linprog(c, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, bounds=bounds, method="highs")
    if res.success and res.x is not None:
        return project_bounded_simplex(res.x[:n_assets], max_weight)
    return np.ones(n_assets, dtype=float) / n_assets


# optimise via black-litterman avec prior hrp et vues conditionnees aux probabilites ml et entropie
def optimize_black_litterman_ml(
    returns: pd.DataFrame,
    cov: np.ndarray,
    regime_probs: np.ndarray,
    past_regimes: np.ndarray | None = None,
    max_weight: float = 0.35,
    prev_weights: np.ndarray | None = None,
    return_details: bool = False,
):
    n = cov.shape[0]
    p = normalize_weights(regime_probs)

    # prior d'equilibre calcule par optimisation inverse sur les poids hrp
    w_eq = optimize_hrp(cov, max_weight=max_weight)
    pi = 2.5 * (cov @ w_eq)

    # estime les rendements conditionnels par regime avec retrecissement bayesien vers pi
    cond_mu = np.tile(pi, (3, 1))
    vals = returns.dropna().values
    if past_regimes is not None and len(past_regimes) == len(vals):
        for k in (0, 1, 2):
            mask = past_regimes == k
            nk = int(np.sum(mask))
            if nk >= 15:
                emp_k = np.mean(vals[mask], axis=0) * 252.0
                shrink = nk / (nk + 60.0)
                cond_mu[k] = shrink * emp_k + (1.0 - shrink) * pi

    # calcule le signal dual momentum (6-1 mois relatif + filtre absolu contre taux court)
    ann_vol = np.sqrt(np.maximum(np.diag(cov), 1e-8))
    symbols = list(returns.columns)
    if len(vals) >= 126:
        # exclut les 21 derniers jours pour filtrer le bruit court terme (skip-month)
        cum_log = np.sum(np.log1p(np.clip(vals[-126:-21], -0.5, 0.5)), axis=0)
        rf_hurdle = cum_log[symbols.index("SHY")] if "SHY" in symbols else 0.012
        rel_z = np.clip((cum_log - np.mean(cum_log)) / max(float(np.std(cum_log)), 1e-6), -2.0, 2.0)
        # reduit la vue des actifs actions qui sous-performent le taux sans risque
        abs_pen = np.array([
            -0.65 if (sym not in DEFENSIVE_SYMBOLS and cum_log[i] < rf_hurdle) else 0.0
            for i, sym in enumerate(symbols)
        ], dtype=float)
        z_mom = np.clip(rel_z + abs_pen, -2.0, 2.0)
    elif len(vals) >= 63:
        mom63 = np.sum(np.log1p(np.clip(vals[-63:], -0.5, 0.5)), axis=0)
        z_mom = np.clip((mom63 - np.mean(mom63)) / max(float(np.std(mom63)), 1e-6), -2.0, 2.0)
    else:
        z_mom = np.zeros(n, dtype=float)
    views_q = p @ cond_mu + 0.11 * ann_vol * z_mom

    # module l'incertitude des vues par l'entropie du modele ml
    tau = 0.05
    entropy = float(normalized_entropy(p))
    omega_diag = (tau / max(1.0 - entropy, 0.12)) * np.maximum(np.diag(cov), 1e-6)
    omega_inv = np.diag(1.0 / omega_diag)

    # resout le posterior black-litterman sans inversion numerique instable
    tau_sigma_inv = np.linalg.solve(tau * cov, np.eye(n))
    post_cov_extra = np.linalg.solve(tau_sigma_inv + omega_inv, np.eye(n))
    mu_bl = post_cov_extra @ (tau_sigma_inv @ pi + omega_inv @ views_q)
    sigma_bl = cov + post_cov_extra

    # adapte l'aversion au risque en continu selon les probabilites de regime
    delta_eff = 2.0 * p[0] + 4.2 * p[1] + 9.5 * p[2]
    gamma_turn = 0.08 if prev_weights is not None else 0.0
    w_ref = prev_weights if prev_weights is not None else w_eq

    def neg_util(w: np.ndarray) -> float:
        turn_pen = gamma_turn * float(np.sum((w - w_ref) ** 2))
        return -(float(w @ mu_bl) - 0.5 * delta_eff * float(w @ sigma_bl @ w) - turn_pen)

    w_raw, _ = _solve_simplex_slsqp(neg_util, w_eq, _weight_cap(n, max_weight))
    w_opt = project_bounded_simplex(w_raw, max_weight)

    if not return_details:
        return w_opt

    details = [
        {
            "symbol": sym,
            "prior_pi_pct": round(float(pi[i]) * 100.0, 2),
            "ml_view_pct": round(float(views_q[i]) * 100.0, 2),
            "posterior_pct": round(float(mu_bl[i]) * 100.0, 2),
            "tilt_bps": round(float((mu_bl[i] - pi[i]) * 10000.0), 1),
        }
        for i, sym in enumerate(returns.columns)
    ]
    return w_opt, details, round(entropy, 3), round(float(delta_eff), 2)


# ajuste l'exposition actions/defensifs en continu et active la protection correlation spy/tlt
def apply_continuous_regime_tilt(
    base_weights: np.ndarray,
    symbols: list[str],
    regime_probs: np.ndarray,
    max_weight: float = 0.35,
    sb_corr: float | None = None,
) -> np.ndarray:
    p = normalize_weights(regime_probs)

    def_idx = [i for i, s in enumerate(symbols) if s in DEFENSIVE_SYMBOLS]
    eq_idx = [i for i, s in enumerate(symbols) if s not in DEFENSIVE_SYMBOLS]
    if not def_idx or not eq_idx:
        return project_bounded_simplex(base_weights, max_weight)

    # budget actions lisse en continu au lieu d'un basculement binaire brutal
    target_eq = float(0.88 * p[0] + 0.58 * p[1] + 0.18 * p[2])
    max_def_cap = len(def_idx) * _weight_cap(len(symbols), max_weight)
    target_def = min(1.0 - target_eq, max_def_cap * 0.98)
    target_eq = 1.0 - target_def

    w = base_weights.copy()
    eq_sum = float(np.sum(w[eq_idx]))
    def_sum = float(np.sum(w[def_idx]))
    w[eq_idx] = (w[eq_idx] / eq_sum * target_eq) if eq_sum > 1e-9 else (target_eq / len(eq_idx))
    w[def_idx] = (w[def_idx] / def_sum * target_def) if def_sum > 1e-9 else (target_def / len(def_idx))
    return apply_stock_bond_protection(w, symbols, sb_corr, max_weight=max_weight)


# applique un volatility targeting continu avec poche cash/shy si la volatilite depasse la cible
def apply_vol_targeting(
    weights: np.ndarray,
    symbols: list[str],
    cov: np.ndarray,
    regime_probs: np.ndarray,
    enabled: bool = True,
) -> tuple[np.ndarray, float]:
    if not enabled:
        return weights, 1.0
    p = normalize_weights(regime_probs)
    target_vol = float(0.145 * p[0] + 0.105 * p[1] + 0.065 * p[2])
    port_vol = float(np.sqrt(max(float(weights @ cov @ weights), 1e-10)))
    scale = float(np.clip(target_vol / max(port_vol, 1e-6), 0.30, 1.0))
    if scale >= 0.995:
        return weights, 1.0

    scaled = weights * scale
    cash_share = 1.0 - scale
    # redirige la poche de reduction de risque vers shy s'il est present dans l'univers
    if "SHY" in symbols:
        scaled[symbols.index("SHY")] += cash_share
        return scaled / scaled.sum(), scale
    return scaled, scale


# calcule une frontiere efficiente reelle sur 24 points sous contraintes long-only et plafond
def compute_efficient_frontier(
    returns: pd.DataFrame, cov: np.ndarray, max_weight: float = 0.35, n_points: int = 24
) -> dict:
    cols = list(returns.columns)
    n = len(cols)
    cap = _weight_cap(n, max_weight)
    mu = shrunk_expected_returns(returns)
    w0 = np.ones(n, dtype=float) / n

    # trouve les extremites de variance minimale et de rendement maximal atteignables
    w_min, _ = _solve_simplex_slsqp(lambda w: float(w @ cov @ w), w0, cap)
    w_max, _ = _solve_simplex_slsqp(lambda w: -float(w @ mu), w0, cap)
    r_min, r_max = float(w_min @ mu), float(w_max @ mu)

    targets = np.linspace(r_min, max(r_max, r_min + 1e-4), n_points)
    vols, rets = [], []
    prev_w = w_min
    for tgt in targets:
        w_t, ok = _solve_simplex_slsqp(
            lambda w: float(w @ cov @ w),
            prev_w,
            cap,
            extra_constraints=({"type": "eq", "fun": lambda w, t=tgt: float(w @ mu) - t},),
        )
        if ok:
            prev_w = w_t
            vols.append(round(float(np.sqrt(max(w_t @ cov @ w_t, 1e-10))) * 100.0, 2))
            rets.append(round(float(w_t @ mu) * 100.0, 2))

    # ajoute la position individuelle de chaque actif sur le plan risque-rendement
    assets = [
        {
            "symbol": sym,
            "vol_pct": round(float(np.sqrt(max(cov[i, i], 1e-10))) * 100.0, 2),
            "ret_pct": round(float(mu[i]) * 100.0, 2),
        }
        for i, sym in enumerate(cols)
    ]
    return {"vols": vols, "rets": rets, "assets": assets}


# calcule les poids par methode choisie en respectant les regles causales et la correlation spy/tlt
def compute_optimizer_weights(
    optimizer_key: str,
    returns: pd.DataFrame,
    cov: np.ndarray,
    regime_probs: np.ndarray,
    past_regimes: np.ndarray | None = None,
    max_weight: float = 0.35,
    prev_weights: np.ndarray | None = None,
    dynamic: bool = True,
) -> np.ndarray:
    symbols = list(returns.columns)
    sb_corr, _ = compute_stock_bond_regime(returns)

    # meta-moteur adaptatif : melange bl-ml (calme), hrp (incertitude) et min-cvar (crise)
    if optimizer_key == "adaptive":
        w_hrp = optimize_hrp(cov, max_weight=max_weight)
        w_cvar = optimize_min_cvar(
            returns, regime_probs=regime_probs if dynamic else None,
            past_regimes=past_regimes if dynamic else None, max_weight=max_weight,
        )
        if not dynamic:
            return project_bounded_simplex(0.5 * w_hrp + 0.5 * w_cvar, max_weight)
        w_bl = optimize_black_litterman_ml(
            returns, cov, regime_probs, past_regimes=past_regimes,
            max_weight=max_weight, prev_weights=prev_weights,
        )
        blend = compute_adaptive_blend_weights(regime_probs)
        w_hrp_d = apply_continuous_regime_tilt(w_hrp, symbols, regime_probs, max_weight=max_weight, sb_corr=sb_corr)
        w_cvar_d = apply_continuous_regime_tilt(w_cvar, symbols, regime_probs, max_weight=max_weight, sb_corr=sb_corr)
        w_bl_p = apply_stock_bond_protection(w_bl, symbols, sb_corr, max_weight=max_weight)
        w_mix = blend["bl_ml"] * w_bl_p + blend["hrp"] * w_hrp_d + blend["min_cvar"] * w_cvar_d
        return project_bounded_simplex(w_mix, max_weight)

    if optimizer_key == "bl_ml":
        if not dynamic:
            return optimize_hrp(cov, max_weight=max_weight)
        w_bl = optimize_black_litterman_ml(
            returns, cov, regime_probs, past_regimes=past_regimes,
            max_weight=max_weight, prev_weights=prev_weights,
        )
        return apply_stock_bond_protection(w_bl, symbols, sb_corr, max_weight=max_weight)

    if optimizer_key == "hrp":
        w = optimize_hrp(cov, max_weight=max_weight)
    elif optimizer_key == "min_cvar":
        w = optimize_min_cvar(
            returns, regime_probs=regime_probs if dynamic else None,
            past_regimes=past_regimes if dynamic else None, max_weight=max_weight,
        )
    elif optimizer_key == "erc":
        w = optimize_erc(cov, max_weight=max_weight)
    else:
        w = optimize_markowitz_robust(returns, cov, max_weight=max_weight)

    if dynamic:
        return apply_continuous_regime_tilt(w, symbols, regime_probs, max_weight=max_weight, sb_corr=sb_corr)
    return w
