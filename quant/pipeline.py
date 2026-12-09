# orchestre le pipeline quantitatif complet et persiste les resultats dans sqlite
import datetime
import time
import uuid
import numpy as np
import pandas as pd

from db.repository import QuantRepository
from quant.backtest import run_causal_backtest_suite, smooth_regime_probs
from quant.data import ASSET_CLASSES, DEFAULT_UNIVERSE, DEFENSIVE_SYMBOLS, load_multi_asset_data
from quant.features import build_features_and_targets
from quant.math_utils import cov_to_corr, shrunk_expected_returns
from quant.ml_regime import WalkForwardRegimeDetector
from quant.options import BlackScholesMerton, build_payoff_and_surface, simulate_self_financed_put_hedge
from quant.portfolio import (
    OPTIMIZER_KEYS,
    apply_stock_bond_protection,
    apply_vol_targeting,
    compute_adaptive_blend_weights,
    compute_efficient_frontier,
    compute_historical_cvar_contrib,
    compute_optimizer_weights,
    compute_stock_bond_regime,
    compute_vol_risk_contrib,
    ledoit_wolf_cov,
    optimize_black_litterman_ml,
)
from quant.risk_lab import run_tail_risk_lab


# calcule les statistiques ex-ante (rendement, volatilite, sharpe, enp) pour un vecteur de poids
def _portfolio_ex_ante_stats(
    weights: np.ndarray,
    symbols: list[str],
    returns: pd.DataFrame,
    cov: np.ndarray,
    risk_free: float = 0.03,
) -> dict:
    w = np.asarray(weights, dtype=float)
    mu = shrunk_expected_returns(returns)
    exp_ret = float(w @ mu)
    exp_vol = float(np.sqrt(max(float(w @ cov @ w), 1e-10)))
    sharpe = (exp_ret - risk_free) / max(exp_vol, 1e-6)
    enp = float(1.0 / max(float(np.sum(w ** 2)), 1e-9))

    rc_vol = compute_vol_risk_contrib(w, cov)
    rc_cvar = compute_historical_cvar_contrib(w, returns)
    eq_share = float(np.sum([w[i] for i, s in enumerate(symbols) if s not in DEFENSIVE_SYMBOLS]))

    return {
        "weights": {sym: round(float(w[i]), 4) for i, sym in enumerate(symbols)},
        "risk_contrib_vol": {sym: round(float(rc_vol[i]), 4) for i, sym in enumerate(symbols)},
        "risk_contrib_cvar": {sym: round(float(rc_cvar[i]), 4) for i, sym in enumerate(symbols)},
        "exp_return_pct": round(exp_ret * 100.0, 2),
        "exp_vol_pct": round(exp_vol * 100.0, 2),
        "exp_sharpe": round(sharpe, 2),
        "enp": round(enp, 2),
        "equity_share_pct": round(eq_share * 100.0, 1),
    }


# execute l'integralite du moteur quantitatif sans look-ahead et retourne le payload json
def run_full_quant_pipeline(
    repo: QuantRepository,
    tickers: list[str] | None = None,
    start_date: str | datetime.date = "2023-01-01",
    model_key: str = "ensemble",
    optimizer_key: str = "adaptive",
    max_weight: float = 0.35,
    fee_bps: float = 10.0,
    slip_bps: float = 5.0,
    vol_target_on: bool = True,
    otm_pct: float = 0.05,
    maturity_days: int = 30,
    force_demo: bool = False,
    force_refresh: bool = False,
    save_to_db: bool = True,
) -> dict:
    t0 = time.perf_counter()
    clean_tickers = [t.strip().upper() for t in (tickers or DEFAULT_UNIVERSE) if t.strip()]
    if not clean_tickers:
        clean_tickers = list(DEFAULT_UNIVERSE)
    if optimizer_key not in OPTIMIZER_KEYS:
        optimizer_key = "adaptive"

    req_start = datetime.date.fromisoformat(start_date) if isinstance(start_date, str) else start_date
    # borne la date de depart entre 2010 et aujourd'hui - 90 jours pour eviter tout dos cpu/ram
    min_start = datetime.date(2010, 1, 1)
    max_start = datetime.date.today() - datetime.timedelta(days=90)
    req_start = max(min_start, min(req_start, max_start))
    df_all, is_demo = load_multi_asset_data(
        clean_tickers, start_date=req_start, repo=repo,
        force_demo=force_demo, force_refresh=force_refresh,
    )

    # etape 1 : features causales et walk-forward purge sans fuite de debut ni de fin
    features_clean, dataset_train, true_labels = build_features_and_targets(df_all, target_horizon=20)
    detector = WalkForwardRegimeDetector(model_type=model_key, horizon=20, embargo=5)
    ml_out = detector.run_walk_forward(dataset_train, features_clean, min_train_window=240, test_step=21)

    # garantit que le backtest demarre uniquement apres la premiere date hors-echantillon
    first_oos_ts = pd.Timestamp(ml_out["first_oos_date"])
    req_ts = pd.Timestamp(req_start)
    effective_start_ts = max(req_ts, first_oos_ts)
    start_clamped = effective_start_ts > req_ts

    valid_mask = ml_out["is_oos"] | ml_out["is_live_tail"]
    eval_mask = (features_clean.index >= effective_start_ts) & valid_mask
    eval_dates = features_clean.index[eval_mask]
    if len(eval_dates) < 30:
        eval_dates = features_clean.index[valid_mask]

    df_view = df_all.loc[eval_dates].copy()
    valid_assets = [t for t in clean_tickers if t in df_all.columns and t != "^VIX" and df_view[t].notna().all()]
    if not valid_assets:
        valid_assets = ["SPY"]

    # extrait les series ml alignees sur la fenetre d'evaluation causale
    probs_all = ml_out["probs"].loc[valid_mask]
    smoothed_all = smooth_regime_probs(probs_all)
    preds_all = ml_out["preds"].loc[valid_mask].astype(int)

    probs_view = ml_out["probs"].loc[eval_dates]
    preds_view = ml_out["preds"].loc[eval_dates].astype(int)
    entropy_view = ml_out["entropy"].loc[eval_dates]
    true_view = true_labels.reindex(eval_dates)
    is_oos_view = ml_out["is_oos"].loc[eval_dates]
    is_tail_view = ml_out["is_live_tail"].loc[eval_dates]

    last_probs = probs_view.iloc[-1].values
    last_smooth_probs = smoothed_all.loc[eval_dates[-1]].values
    current_regime = int(preds_view.iloc[-1])

    # etape 2 : calcul des cinq moteurs d'optimisation sur la fenetre recente (252j) + frontiere
    recent_rets = df_all[valid_assets].pct_change().loc[: eval_dates[-1]].iloc[-252:].dropna()
    cov_curr = ledoit_wolf_cov(recent_rets)
    past_reg_recent = preds_all.reindex(recent_rets.index).values
    past_reg_arg = past_reg_recent if len(past_reg_recent) == len(recent_rets) and not np.isnan(past_reg_recent).any() else None

    # calcule la correlation actions/obligations spy/tlt et le melange adaptatif courant
    sb_corr, sb_mode = compute_stock_bond_regime(recent_rets)
    adaptive_blend = compute_adaptive_blend_weights(last_smooth_probs)

    # calcule une seule fois black-litterman ml avec ses vues detaillees
    w_bl_raw, bl_views, bl_entropy, bl_delta = optimize_black_litterman_ml(
        recent_rets, cov_curr, last_smooth_probs,
        past_regimes=past_reg_arg, max_weight=max_weight, return_details=True,
    )
    w_bl_dyn = apply_stock_bond_protection(w_bl_raw, valid_assets, sb_corr, max_weight=max_weight)

    optimizers_out = {}
    for opt_k in OPTIMIZER_KEYS:
        w_stat = compute_optimizer_weights(
            opt_k, recent_rets, cov_curr, last_smooth_probs,
            past_regimes=past_reg_arg, max_weight=max_weight, dynamic=False,
        )
        w_dyn = (
            w_bl_dyn
            if opt_k == "bl_ml"
            else compute_optimizer_weights(
                opt_k, recent_rets, cov_curr, last_smooth_probs,
                past_regimes=past_reg_arg, max_weight=max_weight, dynamic=True,
            )
        )
        w_dyn_vt, vt_scale = apply_vol_targeting(w_dyn, valid_assets, cov_curr, last_smooth_probs, enabled=vol_target_on)
        stat_info = _portfolio_ex_ante_stats(w_stat, valid_assets, recent_rets, cov_curr)
        dyn_info = _portfolio_ex_ante_stats(w_dyn_vt, valid_assets, recent_rets, cov_curr)
        dyn_info["vol_scale"] = round(float(vt_scale), 3)
        optimizers_out[opt_k] = {"static": stat_info, "dynamic": dyn_info}

    # calcule la frontiere efficiente et la matrice de correlation ledoit-wolf
    frontier = compute_efficient_frontier(recent_rets, cov_curr, max_weight=max_weight, n_points=24)
    corr_mat = cov_to_corr(cov_curr)

    # etape 3 : backtest institutionnel causal indexe sur le nombre de runs sqlite pour le dsr
    n_trials = repo.count_runs() + 1
    bt_out = run_causal_backtest_suite(
        df_all=df_all, eval_dates=eval_dates, assets=valid_assets,
        probs_all=probs_all, preds_all=preds_all,
        active_optimizer=optimizer_key, max_weight=max_weight,
        fee_bps=fee_bps, slip_bps=slip_bps,
        vol_target_on=vol_target_on, n_trials=n_trials,
    )

    # etape 4 : options bsm-skew auto-financees, grecques et profil de payoff
    spot_spy = df_view["SPY"]
    vix_ser = df_view["^VIX"]
    last_spot = float(spot_spy.iloc[-1])
    last_vix = float(vix_ser.iloc[-1])
    greeks = BlackScholesMerton.compute_greeks(
        spot=last_spot, strike=last_spot * (1.0 - otm_pct),
        t_days=maturity_days, r=0.03, atm_vol=last_vix / 100.0, q=0.014,
    )
    hedge_sim = simulate_self_financed_put_hedge(
        spot_spy, vix_ser, smoothed_all["P2"].reindex(eval_dates),
        otm_pct=otm_pct, maturity_days=min(maturity_days, 21),
    )
    payoff_data = build_payoff_and_surface(
        spot=last_spot, otm_pct=otm_pct, maturity_days=maturity_days, atm_vol=last_vix / 100.0
    )

    # etape 5 : laboratoire de risque de queue (monte carlo markovien student-t + euler cvar + stress)
    active_w_dict = optimizers_out[optimizer_key]["dynamic"]["weights"]
    active_w_vec = np.array([active_w_dict[s] for s in valid_assets], dtype=float)
    full_eval_rets = df_all[valid_assets].pct_change().loc[eval_dates].dropna()
    risk_lab = run_tail_risk_lab(
        returns=full_eval_rets,
        regimes=preds_view,
        current_probs=last_smooth_probs,
        transition_matrix=ml_out["transition_matrix"],
        weights=active_w_vec,
        last_spot=last_spot,
        last_vix=last_vix,
        otm_pct=otm_pct,
        horizon_days=63,
        n_sims=3000,
    )

    run_id = str(uuid.uuid4())
    elapsed_sec = round(time.perf_counter() - t0, 2)

    payload = {
        "meta": {
            "run_id": run_id,
            "created_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "tickers": valid_assets,
            "asset_classes": {s: ASSET_CLASSES.get(s, "Multi-Asset") for s in valid_assets},
            "requested_start": req_start.strftime("%Y-%m-%d"),
            "effective_start": eval_dates[0].strftime("%Y-%m-%d"),
            "start_clamped": bool(start_clamped),
            "end_date": eval_dates[-1].strftime("%Y-%m-%d"),
            "n_sessions": int(len(eval_dates)),
            "model_key": model_key,
            "optimizer_key": optimizer_key,
            "max_weight": float(max_weight),
            "fee_bps": float(fee_bps),
            "slip_bps": float(slip_bps),
            "vol_target_on": bool(vol_target_on),
            "otm_pct": float(otm_pct),
            "maturity_days": int(maturity_days),
            "is_demo": bool(is_demo),
            "elapsed_sec": elapsed_sec,
            "last_spot": round(last_spot, 2),
            "last_vix": round(last_vix, 2),
        },
        "ml": {
            "current_regime": current_regime,
            "last_probs": {
                "p0": round(float(last_probs[0]), 4),
                "p1": round(float(last_probs[1]), 4),
                "p2": round(float(last_probs[2]), 4),
            },
            "last_smooth_probs": {
                "p0": round(float(last_smooth_probs[0]), 4),
                "p1": round(float(last_smooth_probs[1]), 4),
                "p2": round(float(last_smooth_probs[2]), 4),
            },
            "live_temperature": ml_out["live_temperature"],
            "metrics": ml_out["metrics"],
            "confusion_matrix": ml_out["confusion_matrix"],
            "calibration_curve": ml_out["calibration_curve"],
            "transition_matrix": ml_out["transition_matrix"],
            "sojourn_days": ml_out["sojourn_days"],
            "feature_importance": [
                {"feature": k, "importance_pct": round(float(v) * 100.0, 2)}
                for k, v in ml_out["feat_imp"].items()
            ],
            "series": {
                "dates": [d.strftime("%Y-%m-%d") for d in eval_dates],
                "spy": [round(float(v), 2) for v in spot_spy.values],
                "vix": [round(float(v), 2) for v in vix_ser.values],
                "p0": [round(float(v), 4) for v in probs_view["P0"].values],
                "p1": [round(float(v), 4) for v in probs_view["P1"].values],
                "p2": [round(float(v), 4) for v in probs_view["P2"].values],
                "pred_regime": [int(v) for v in preds_view.values],
                "true_regime": [int(v) if pd.notna(v) else None for v in true_view.values],
                "entropy": [round(float(v), 4) for v in entropy_view.values],
                "is_oos": [bool(v) for v in is_oos_view.values],
                "is_live_tail": [bool(v) for v in is_tail_view.values],
            },
        },
        "portfolio": {
            "symbols": valid_assets,
            "optimizers": optimizers_out,
            "efficient_frontier": frontier,
            "bl_views": bl_views,
            "bl_entropy": bl_entropy,
            "bl_delta_eff": bl_delta,
            "stock_bond_corr": sb_corr,
            "stock_bond_mode": sb_mode,
            "adaptive_blend": adaptive_blend,
            "correlation": {
                "symbols": valid_assets,
                "matrix": [[round(float(c), 3) for c in row] for row in corr_mat],
            },
        },
        "backtest": bt_out,
        "options": {
            "greeks": greeks,
            "hedge_sim": hedge_sim,
            "payoff": payoff_data,
            "hedge_currently_active": bool(last_smooth_probs[2] > 0.35),
        },
        "risk_lab": risk_lab,
    }

    if save_to_db:
        repo.save_run(payload)
    payload["db_stats"] = repo.get_db_stats()
    return payload
