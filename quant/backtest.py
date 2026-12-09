# backtester institutionnel strictement causal avec drift des poids, no-trade zone et psr/dsr
import numpy as np
import pandas as pd
from scipy.stats import norm

from quant.math_utils import compute_drawdown, compute_var_cvar
from quant.portfolio import (
    OPTIMIZER_KEYS,
    apply_vol_targeting,
    compute_optimizer_weights,
    ledoit_wolf_cov,
)

EULER_GAMMA = 0.5772156649015329


# filtre causalement les probabilites ml par moyenne exponentielle pour limiter le whipsaw
def smooth_regime_probs(probs: pd.DataFrame, alpha: float = 0.35) -> pd.DataFrame:
    smoothed = probs[["P0", "P1", "P2"]].ewm(alpha=alpha, adjust=False).mean()
    row_sum = smoothed.sum(axis=1).replace(0.0, 1.0)
    return smoothed.div(row_sum, axis=0)


# calcule les ratios financiers standards plus le psr et le deflated sharpe ratio (dsr)
def compute_institutional_metrics(
    wealth: np.ndarray,
    daily_rets: np.ndarray,
    turnover_arr: np.ndarray,
    friction_arr: np.ndarray,
    n_trials: int = 1,
    risk_free_rate: float = 0.03,
) -> dict:
    n = len(daily_rets)
    if n < 10:
        return {
            "total_return": 0.0, "cagr": 0.0, "ann_vol": 0.0, "sharpe": 0.0,
            "sortino": 0.0, "calmar": 0.0, "max_drawdown": 0.0, "cvar_95": 0.0,
            "turnover_ann": 0.0, "friction_bps": 0.0, "psr": 0.5, "dsr": 0.5,
        }

    rf_daily = risk_free_rate / 252.0
    excess = daily_rets - rf_daily
    total_ret = float(wealth[-1] / wealth[0] - 1.0)
    n_years = max(n / 252.0, 0.08)
    cagr = float((wealth[-1] / wealth[0]) ** (1.0 / n_years) - 1.0)

    # sharpe conforme aux rendements excedentaires journaliers annualises
    ex_std = float(np.std(excess, ddof=1))
    ann_vol = float(np.std(daily_rets, ddof=1) * np.sqrt(252.0))
    sr_daily = float(np.mean(excess) / ex_std) if ex_std > 1e-9 else 0.0
    sharpe = sr_daily * np.sqrt(252.0)

    # sortino base sur la semi-deviation cible sur la totalite des n seances
    downside_sq = np.minimum(excess, 0.0) ** 2
    semi_dev_ann = float(np.sqrt(np.mean(downside_sq)) * np.sqrt(252.0))
    sortino = float((np.mean(excess) * 252.0) / semi_dev_ann) if semi_dev_ann > 1e-9 else 0.0

    # drawdown maximal et ratio de calmar
    max_dd = float(np.min(compute_drawdown(wealth)))
    calmar = float(cagr / abs(max_dd)) if max_dd < -1e-6 else 0.0

    # expected shortfall (cvar 95%) sur les rendements journaliers
    _, cvar95_loss = compute_var_cvar(-daily_rets, alpha=0.95)
    cvar95 = -cvar95_loss * 100.0

    # turnover annualise et impact des couts de transaction en bps/an
    turnover_ann = float(np.sum(turnover_arr) / n_years) * 100.0
    friction_bps = float(np.sum(friction_arr) / n_years) * 10000.0

    # psr et deflated sharpe ratio (bailey & lopez de prado) corriges par k essais sqlite
    s_ser = pd.Series(excess)
    skew = float(np.clip(s_ser.skew(), -4.0, 4.0)) if n > 15 else 0.0
    kurt = float(np.clip(s_ser.kurt() + 3.0, 1.5, 25.0)) if n > 15 else 3.0
    sr_denom = np.sqrt(max(1.0 - skew * sr_daily + ((kurt - 1.0) / 4.0) * (sr_daily ** 2), 1e-6))

    psr = float(norm.cdf((sr_daily * np.sqrt(n - 1)) / sr_denom))
    k_eff = max(int(n_trials), 2)
    sr_std_trials = 0.035
    sr_star = sr_std_trials * (
        (1.0 - EULER_GAMMA) * norm.ppf(1.0 - 1.0 / k_eff)
        + EULER_GAMMA * norm.ppf(1.0 - 1.0 / (k_eff * np.e))
    )
    dsr = float(norm.cdf(((sr_daily - sr_star) * np.sqrt(n - 1)) / sr_denom))

    return {
        "total_return": round(float(total_ret) * 100.0, 2),
        "cagr": round(float(cagr) * 100.0, 2),
        "ann_vol": round(float(ann_vol) * 100.0, 2),
        "sharpe": round(float(sharpe), 2),
        "sortino": round(float(sortino), 2),
        "calmar": round(float(calmar), 2),
        "max_drawdown": round(float(max_dd) * 100.0, 2),
        "cvar_95": round(float(cvar95), 2),
        "turnover_ann": round(float(turnover_ann), 1),
        "friction_bps": round(float(friction_bps), 1),
        "psr": round(float(psr) * 100.0, 1),
        "dsr": round(float(dsr) * 100.0, 1),
    }


# assemble les courbes de richesse, drawdown et frictions dans un format json uniforme
def _pack_backtest_series(
    daily_rets: np.ndarray,
    turnover_arr: np.ndarray,
    friction_arr: np.ndarray,
    vol_scales: np.ndarray | None = None,
    roll_sharpe: np.ndarray | None = None,
) -> tuple[dict, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    n = len(daily_rets)
    wealth = 100.0 * np.cumprod(1.0 + daily_rets)
    drawdown = compute_drawdown(wealth) * 100.0
    series = {
        "wealth": [round(float(v), 2) for v in wealth],
        "daily_return": [round(float(v), 6) for v in daily_rets],
        "drawdown": [round(float(v), 2) for v in drawdown],
        "turnover": [round(float(v) * 100.0, 2) for v in turnover_arr],
        "cum_friction_bps": [round(float(v), 2) for v in np.cumsum(friction_arr) * 10000.0],
        "vol_scale": [round(float(v), 3) for v in vol_scales] if vol_scales is not None else [1.0] * n,
        "rolling_sharpe": [round(float(v), 2) for v in roll_sharpe] if roll_sharpe is not None else [0.0] * n,
    }
    return series, wealth, daily_rets, turnover_arr, friction_arr


# simule une strategie avec rebalancement strictement causal, drift des poids et bande de non-trading
def _simulate_causal_strategy(
    df_all_rets: pd.DataFrame,
    eval_dates: pd.DatetimeIndex,
    assets: list[str],
    smoothed_probs: pd.DataFrame,
    preds_all: pd.Series,
    optimizer_key: str,
    max_weight: float,
    fee_bps: float,
    slip_bps: float,
    vol_target_on: bool,
    no_trade_tol: float = 0.04,
    risk_free_rate: float = 0.03,
) -> tuple[dict, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    n = len(eval_dates)
    cost_rate = (fee_bps + slip_bps) / 10000.0
    rf_daily = risk_free_rate / 252.0
    all_idx = df_all_rets.index
    pos_map = {dt: i for i, dt in enumerate(all_idx)}

    # initialise les poids au premier jour a partir des seules donnees strictement anterieures
    first_pos = pos_map[eval_dates[0]]
    hist0 = df_all_rets[assets].iloc[max(0, first_pos - 252) : first_pos].dropna()
    p0 = smoothed_probs.loc[eval_dates[0]].values
    past_reg0 = preds_all.reindex(hist0.index).dropna().values
    cov0 = ledoit_wolf_cov(hist0)
    w_init = compute_optimizer_weights(
        optimizer_key, hist0, cov0, p0,
        past_regimes=past_reg0 if len(past_reg0) == len(hist0) else None,
        max_weight=max_weight, dynamic=True,
    )
    w_curr, scale_curr = apply_vol_targeting(w_init, assets, cov0, p0, enabled=vol_target_on)
    cash_curr = max(1.0 - float(np.sum(w_curr)), 0.0)
    last_rebal_p = p0.copy()

    daily_rets = np.zeros(n, dtype=float)
    turnover_arr = np.zeros(n, dtype=float)
    friction_arr = np.zeros(n, dtype=float)
    vol_scales = np.ones(n, dtype=float)
    vol_scales[0] = scale_curr

    asset_rets_eval = df_all_rets.loc[eval_dates, assets].fillna(0.0).values

    for i in range(1, n):
        dt_prev = eval_dates[i - 1]
        p_prev = smoothed_probs.loc[dt_prev].values
        prev_pos = pos_map[dt_prev]

        # reoptimise mensuellement (21 seances) ou lors d'une bascule nette de regime
        regime_shift = float(np.sum(np.abs(p_prev - last_rebal_p))) > 0.28
        scheduled = (i % 21 == 0)
        if scheduled or regime_shift:
            hist = df_all_rets[assets].iloc[max(0, prev_pos - 252) : prev_pos + 1].dropna()
            if len(hist) >= 30:
                cov = ledoit_wolf_cov(hist)
                past_reg = preds_all.reindex(hist.index).values
                w_tgt = compute_optimizer_weights(
                    optimizer_key, hist, cov, p_prev,
                    past_regimes=past_reg if len(past_reg) == len(hist) else None,
                    max_weight=max_weight, prev_weights=w_curr, dynamic=True,
                )
                w_tgt, scale_curr = apply_vol_targeting(w_tgt, assets, cov, p_prev, enabled=vol_target_on)
                cash_tgt = max(1.0 - float(np.sum(w_tgt)), 0.0)
                l1_diff = float(np.sum(np.abs(w_tgt - w_curr)) + abs(cash_tgt - cash_curr))

                # ignore les micro-ajustements inferieurs a la zone de non-trading
                if l1_diff >= no_trade_tol or scheduled:
                    turnover = 0.5 * l1_diff
                    friction = turnover * cost_rate
                    turnover_arr[i] = turnover
                    friction_arr[i] = friction
                    w_curr = w_tgt
                    cash_curr = cash_tgt
                    last_rebal_p = p_prev.copy()

        vol_scales[i] = scale_curr
        r_vec = asset_rets_eval[i]
        gross_ret = float(np.dot(w_curr, r_vec)) + cash_curr * rf_daily
        net_ret = gross_ret - friction_arr[i]
        daily_rets[i] = net_ret

        # propage le drift exact des poids suite aux mouvements de marche du jour
        denom = max(1.0 + gross_ret, 1e-6)
        w_curr = w_curr * (1.0 + r_vec) / denom
        cash_curr = cash_curr * (1.0 + rf_daily) / denom

    # calcule le sharpe glissant sur 63 seances
    ret_ser = pd.Series(daily_rets - rf_daily)
    roll_mean = ret_ser.rolling(63, min_periods=25).mean() * 252.0
    roll_std = ret_ser.rolling(63, min_periods=25).std() * np.sqrt(252.0)
    roll_sharpe = (roll_mean / roll_std.replace(0.0, np.nan)).clip(-6.0, 6.0).fillna(0.0).values
    return _pack_backtest_series(daily_rets, turnover_arr, friction_arr, vol_scales, roll_sharpe)


# simule un benchmark buy-and-hold ou 60/40 avec drift realiste et rebalancement mensuel
def _simulate_benchmark(
    df_eval: pd.DataFrame, weights: dict[str, float], fee_bps: float, slip_bps: float, rebal_every: int = 21
):
    cols = [c for c in weights if c in df_eval.columns]
    target_w = np.array([weights[c] for c in cols], dtype=float)
    target_w /= target_w.sum()

    rets = df_eval[cols].pct_change().fillna(0.0).values
    n = len(rets)
    cost_rate = (fee_bps + slip_bps) / 10000.0

    w_curr = target_w.copy()
    daily_rets = np.zeros(n, dtype=float)
    turnover_arr = np.zeros(n, dtype=float)
    friction_arr = np.zeros(n, dtype=float)

    for i in range(1, n):
        if rebal_every > 0 and i % rebal_every == 0:
            turn = 0.5 * float(np.sum(np.abs(target_w - w_curr)))
            fric = turn * cost_rate
            turnover_arr[i] = turn
            friction_arr[i] = fric
            w_curr = target_w.copy()
        r_vec = rets[i]
        gross = float(np.dot(w_curr, r_vec))
        daily_rets[i] = gross - friction_arr[i]
        w_curr = w_curr * (1.0 + r_vec) / max(1.0 + gross, 1e-6)

    return _pack_backtest_series(daily_rets, turnover_arr, friction_arr)


# orchestre le backtest comparatif multi-optimiseurs et benchmarks strictement sans look-ahead
def run_causal_backtest_suite(
    df_all: pd.DataFrame,
    eval_dates: pd.DatetimeIndex,
    assets: list[str],
    probs_all: pd.DataFrame,
    preds_all: pd.Series,
    active_optimizer: str,
    max_weight: float,
    fee_bps: float,
    slip_bps: float,
    vol_target_on: bool,
    n_trials: int,
) -> dict:
    df_all_rets = df_all[assets].pct_change().fillna(0.0)
    smoothed = smooth_regime_probs(probs_all.ffill().fillna(1.0 / 3.0))

    series_map = {}
    metrics_list = []

    # backteste chacun des cinq moteurs d'optimisation causalement pour comparaison directe
    for opt_key in OPTIMIZER_KEYS:
        ser, wealth, rets, turn, fric = _simulate_causal_strategy(
            df_all_rets, eval_dates, assets, smoothed, preds_all,
            optimizer_key=opt_key, max_weight=max_weight,
            fee_bps=fee_bps, slip_bps=slip_bps, vol_target_on=vol_target_on,
        )
        met = compute_institutional_metrics(wealth, rets, turn, fric, n_trials=n_trials)
        series_map[opt_key] = ser
        metrics_list.append({"key": opt_key, "is_active": opt_key == active_optimizer, **met})

        # expose aussi la cle standardisee active_engine pour les requetes sql
        if opt_key == active_optimizer:
            series_map["active_engine"] = ser
            metrics_list.insert(0, {"key": "active_engine", "is_active": True, **met})

    # ajoute les benchmarks classiques avec drift realiste (60/40 mensuel et spy buy & hold)
    df_eval = df_all.loc[eval_dates]
    bond_col = "TLT" if "TLT" in df_eval.columns else ("SHY" if "SHY" in df_eval.columns else "SPY")
    for b_key, b_weights, rebal in (
        ("bench_60_40", {"SPY": 0.60, bond_col: 0.40}, 21),
        ("bench_spy", {"SPY": 1.0}, 0),
    ):
        ser, wealth, rets, turn, fric = _simulate_benchmark(
            df_eval, b_weights, fee_bps=fee_bps, slip_bps=slip_bps, rebal_every=rebal
        )
        met = compute_institutional_metrics(wealth, rets, turn, fric, n_trials=1)
        series_map[b_key] = ser
        metrics_list.append({"key": b_key, "is_active": False, **met})

    return {
        "dates": [d.strftime("%Y-%m-%d") for d in eval_dates],
        "active_optimizer": active_optimizer,
        "n_trials_dsr": int(max(n_trials, 1)),
        "series": series_map,
        "metrics": metrics_list,
    }
