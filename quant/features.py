# construit les features cross-asset causales et les labels ajustes par la volatilite
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view


# calcule le rsi de wilder par moyenne exponentielle strictement causale
def _wilder_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()
    rs = gain / loss.replace(0.0, 1e-9)
    return 100.0 - (100.0 / (1.0 + rs))


# estime la correlation moyenne pairwise et l'absorption ratio de kritzman sur une fenetre
def _cross_asset_systemic_metrics(log_rets: pd.DataFrame, window: int = 63) -> tuple[pd.Series, pd.Series]:
    n_obs, n_assets = log_rets.shape
    mean_corr = np.full(n_obs, np.nan)
    absorption = np.full(n_obs, np.nan)
    if n_assets < 2:
        return (
            pd.Series(0.0, index=log_rets.index),
            pd.Series(1.0, index=log_rets.index),
        )

    vals = log_rets.values
    for t in range(window - 1, n_obs):
        block = vals[t - window + 1 : t + 1]
        # filtre les colonnes disponibles et non constantes dans la fenetre courante
        valid_cols = np.all(np.isfinite(block), axis=0) & (np.std(block, axis=0) > 1e-9)
        if valid_cols.sum() < 2:
            continue
        sub = block[:, valid_cols]
        c_mat = np.corrcoef(sub, rowvar=False)
        k = c_mat.shape[0]
        off_diag = (np.sum(c_mat) - k) / max(k * (k - 1), 1)
        mean_corr[t] = float(np.clip(off_diag, -1.0, 1.0))

        # absorbe la part de variance expliquee par la premiere composante principale
        eigvals = np.linalg.eigvalsh(c_mat)
        absorption[t] = float(eigvals[-1] / max(np.sum(eigvals), 1e-9))

    return (
        pd.Series(mean_corr, index=log_rets.index).ffill(),
        pd.Series(absorption, index=log_rets.index).ffill(),
    )


# calcule les poids d'unicite afml avec decroissance temporelle et equilibrage modere
def compute_sample_weights(y_train: np.ndarray, horizon: int = 20, half_life: float = 504.0) -> np.ndarray:
    n = len(y_train)
    if n == 0:
        return np.array([], dtype=float)

    # compte le nombre de labels actifs chevauchant chaque date t
    concurrency = np.zeros(n + horizon + 1, dtype=float)
    for i in range(n):
        concurrency[i : i + horizon + 1] += 1.0
    inv_c = 1.0 / np.maximum(concurrency, 1.0)
    csum = np.concatenate([[0.0], np.cumsum(inv_c)])
    uniqueness = (csum[horizon + 1 : n + horizon + 1] - csum[:n]) / float(horizon + 1)

    # applique une demi-vie de deux ans pour privilegier la structure de marche recente
    ages = np.arange(n - 1, -1, -1, dtype=float)
    decay = np.exp(-np.log(2.0) * ages / half_life)

    # compense moderement le desequilibre des classes sans casser la calibration
    classes, counts = np.unique(y_train, return_counts=True)
    class_factor = {int(c): (n / (len(classes) * float(cnt))) ** 0.35 for c, cnt in zip(classes, counts)}
    cls_w = np.array([class_factor[int(c)] for c in y_train], dtype=float)

    w = uniqueness * decay * cls_w
    return w / max(float(np.mean(w)), 1e-9)


# construit la matrice de features causales et la cible triple-barriere ajustee par volatilite
def build_features_and_targets(
    df_prices: pd.DataFrame, target_horizon: int = 20
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    spy = df_prices["SPY"].copy()
    vix = df_prices["^VIX"].copy() if "^VIX" in df_prices.columns else (
        spy.pct_change().rolling(21).std() * np.sqrt(252.0) * 100.0
    )

    log_ret = np.log(spy / spy.shift(1))
    vol10 = log_ret.rolling(10).std() * np.sqrt(252.0)
    vol21 = log_ret.rolling(21).std() * np.sqrt(252.0)
    vol63 = log_ret.rolling(63).std() * np.sqrt(252.0)
    daily_vol63 = log_ret.rolling(63).std().replace(0.0, np.nan)

    feat = pd.DataFrame(index=df_prices.index)

    # momentum normalise par la volatilite sur quatre horizons
    for h in (5, 21, 63, 126):
        feat[f"mom_vol_{h}d"] = np.log(spy / spy.shift(h)) / (daily_vol63 * np.sqrt(h))

    # structure de tendance et profondeur de drawdown courant
    sma50 = spy.rolling(50).mean()
    sma200 = spy.rolling(200).mean()
    feat["dist_sma50"] = spy / sma50 - 1.0
    feat["dist_sma200"] = spy / sma200 - 1.0
    feat["ratio_sma50_200"] = sma50 / sma200 - 1.0
    feat["rsi_14"] = _wilder_rsi(spy, 14) / 100.0
    feat["dd_63d"] = spy / spy.rolling(63).max() - 1.0
    feat["dd_252d"] = spy / spy.rolling(252, min_periods=126).max() - 1.0

    # regime de volatilite, asymetrie baissiere et queues de distribution
    feat["vol_21d"] = vol21
    feat["vol_ratio_10_63"] = (vol10 / vol63.replace(0.0, np.nan)).clip(0.2, 4.0)
    down_semi = np.sqrt((log_ret.clip(upper=0.0) ** 2).rolling(21).mean()) * np.sqrt(252.0)
    feat["downside_vol_share"] = (down_semi / vol21.replace(0.0, np.nan)).clip(0.0, 2.0)
    feat["skew_63d"] = log_ret.rolling(63).skew().clip(-4.0, 4.0)
    feat["kurt_63d"] = log_ret.rolling(63).kurt().clip(-3.0, 12.0)

    # stress implicite vix et prime de risque de volatilite (vrp)
    vix_mean126 = vix.rolling(126, min_periods=40).mean()
    vix_std126 = vix.rolling(126, min_periods=40).std().replace(0.0, np.nan)
    feat["vix_zscore_126"] = ((vix - vix_mean126) / vix_std126).clip(-4.0, 5.0)
    feat["vix_stretch_20"] = (vix / vix.rolling(20).mean().replace(0.0, np.nan) - 1.0).clip(-0.6, 1.5)
    feat["vrp_spread"] = (vix / 100.0) - vol21
    feat["vix_chg_5d"] = np.log(vix / vix.shift(5)).clip(-1.0, 1.5)

    # indicateurs de persistance et ratio de variance
    feat["autocorr_1_42d"] = log_ret.rolling(42).apply(
        lambda x: float(np.corrcoef(x[:-1], x[1:])[0, 1]) if np.std(x[:-1]) > 1e-9 and np.std(x[1:]) > 1e-9 else 0.0,
        raw=True,
    )
    var5 = log_ret.rolling(5).sum().rolling(63).var()
    var1 = log_ret.rolling(63).var().replace(0.0, np.nan)
    feat["variance_ratio_5d"] = (var5 / (5.0 * var1)).clip(0.1, 3.0)

    # signaux cross-asset conditionnes a la presence effective des actifs dans l'univers
    if "TLT" in df_prices.columns and df_prices["TLT"].notna().sum() > 220:
        ratio_st = np.log(spy / df_prices["TLT"])
        feat["spy_tlt_mom_21d"] = ratio_st.diff(21)
        feat["spy_tlt_corr_63d"] = log_ret.rolling(63).corr(np.log(df_prices["TLT"] / df_prices["TLT"].shift(1)))
    if "GLD" in df_prices.columns and df_prices["GLD"].notna().sum() > 220:
        ratio_gs = np.log(df_prices["GLD"] / spy)
        feat["gld_spy_mom_21d"] = ratio_gs.diff(21)

    asset_cols = [c for c in df_prices.columns if c != "^VIX"]
    if len(asset_cols) >= 2:
        asset_log_rets = np.log(df_prices[asset_cols] / df_prices[asset_cols].shift(1))
        mean_corr, absorption = _cross_asset_systemic_metrics(asset_log_rets, window=63)
        feat["mean_pairwise_corr"] = mean_corr
        feat["absorption_ratio"] = absorption
        feat["cross_dispersion_21d"] = df_prices[asset_cols].pct_change(21).std(axis=1)

    features_clean = feat.replace([np.inf, -np.inf], np.nan).dropna().copy()

    # calcule le rendement forward et le pire drawdown intra-fenetre par vue glissante vectorisee
    spy_vals = spy.values
    n = len(spy_vals)
    fwd_ret = pd.Series(np.nan, index=spy.index, dtype=float)
    fwd_dd = pd.Series(np.nan, index=spy.index, dtype=float)
    if n > target_horizon + 1:
        windows = sliding_window_view(spy_vals, target_horizon + 1)
        peaks = np.maximum.accumulate(windows, axis=1)
        dds = (windows - peaks) / np.maximum(peaks, 1e-9)
        fwd_dd.iloc[: len(windows)] = np.min(dds, axis=1)
        fwd_ret.iloc[: len(windows)] = windows[:, -1] / windows[:, 0] - 1.0

    # calibre les barrieres sur la volatilite ewma causale au moment t
    ewma_daily_vol = log_ret.ewm(span=21, adjust=False).std()
    sigma_h = (ewma_daily_vol * np.sqrt(target_horizon)).clip(lower=0.025, upper=0.12)

    labels = pd.Series(np.nan, index=spy.index, dtype=float)
    valid_lbl = fwd_ret.notna() & fwd_dd.notna() & sigma_h.notna()
    cond_bear = valid_lbl & ((fwd_ret < -0.75 * sigma_h) | (fwd_dd < -1.50 * sigma_h))
    cond_bull = valid_lbl & (~cond_bear) & (fwd_ret > 0.50 * sigma_h) & (fwd_dd > -0.90 * sigma_h)
    cond_neut = valid_lbl & (~cond_bear) & (~cond_bull)

    labels.loc[cond_neut] = 1
    labels.loc[cond_bull] = 0
    labels.loc[cond_bear] = 2

    dataset_train = features_clean.copy()
    dataset_train["Target"] = labels.reindex(features_clean.index)
    dataset_train = dataset_train.dropna(subset=["Target"]).copy()
    dataset_train["Target"] = dataset_train["Target"].astype(int)

    return features_clean, dataset_train, labels.reindex(features_clean.index)
