# modele black-scholes-merton avec dividende, skew de volatilite et couverture auto-financee
import numpy as np
import pandas as pd
from scipy.stats import norm

from quant.math_utils import compute_drawdown

TRADING_DAYS = 252.0


# pricer analytique black-scholes-merton pour puts europeens avec dividende et skew
class BlackScholesMerton:
    # applique un skew parametrique realiste sur la volatilite implicite d'un put otm
    @staticmethod
    def implied_skew_vol(spot: float, strike: float, t_years: float, atm_vol: float) -> float:
        m = np.log(max(strike, 1e-6) / max(spot, 1e-6))
        t_eff = max(t_years, 1.0 / 12.0)
        skew_mult = 1.0 - 0.25 * (m / np.sqrt(t_eff)) + 0.50 * (m ** 2)
        return float(np.clip(atm_vol * skew_mult, 0.08, 1.50))

    # calcule les termes d1 et d2 en integrant le taux de dividende continu q
    @staticmethod
    def _d1_d2(spot: float, strike: float, t_years: float, r: float, q: float, sigma: float) -> tuple[float, float]:
        t = max(t_years, 1e-5)
        sig = max(sigma, 0.05)
        sqt = np.sqrt(t)
        d1 = (np.log(spot / strike) + (r - q + 0.5 * sig ** 2) * t) / (sig * sqt)
        d2 = d1 - sig * sqt
        return float(d1), float(d2)

    # evalue la prime theorique d'un put europeen avec dividende et skew optionnel
    @classmethod
    def put_price(
        cls, spot: float, strike: float, t_years: float, r: float, sigma: float, q: float = 0.014, use_skew: bool = True
    ) -> float:
        if t_years <= 1e-5:
            return float(max(strike - spot, 0.0))
        eff_sig = cls.implied_skew_vol(spot, strike, t_years, sigma) if use_skew else max(sigma, 0.05)
        d1, d2 = cls._d1_d2(spot, strike, t_years, r, q, eff_sig)
        price = strike * np.exp(-r * t_years) * norm.cdf(-d2) - spot * np.exp(-q * t_years) * norm.cdf(-d1)
        return float(max(price, max(strike - spot, 0.0)))

    # calcule les grecques completes (delta, gamma, theta journalier, vega 1%, vanna)
    @classmethod
    def compute_greeks(
        cls, spot: float, strike: float, t_days: float, r: float = 0.03, atm_vol: float = 0.18, q: float = 0.014
    ) -> dict:
        t_years = max(t_days / TRADING_DAYS, 1e-4)
        eff_sig = cls.implied_skew_vol(spot, strike, t_years, atm_vol)
        d1, d2 = cls._d1_d2(spot, strike, t_years, r, q, eff_sig)
        pdf_d1 = float(norm.pdf(d1))
        sqt = np.sqrt(t_years)
        disc_q = np.exp(-q * t_years)
        disc_r = np.exp(-r * t_years)

        cdf_neg_d1 = float(norm.cdf(-d1))
        cdf_neg_d2 = float(norm.cdf(-d2))
        delta = -disc_q * cdf_neg_d1
        gamma = (disc_q * pdf_d1) / (spot * eff_sig * sqt)
        theta_ann = (
            -(spot * disc_q * pdf_d1 * eff_sig) / (2.0 * sqt)
            + r * strike * disc_r * cdf_neg_d2
            - q * spot * disc_q * cdf_neg_d1
        )
        theta_daily = theta_ann / TRADING_DAYS
        vega_1pct = spot * disc_q * pdf_d1 * sqt * 0.01
        vanna = -disc_q * pdf_d1 * (d2 / eff_sig) * 0.01
        put_px = max(strike * disc_r * cdf_neg_d2 - spot * disc_q * cdf_neg_d1, max(strike - spot, 0.0))

        return {
            "spot": round(float(spot), 2),
            "strike": round(float(strike), 2),
            "maturity_days": int(round(t_days)),
            "atm_vol_pct": round(float(atm_vol) * 100.0, 2),
            "skew_vol_pct": round(float(eff_sig) * 100.0, 2),
            "put_price": round(float(put_px), 2),
            "put_cost_pct": round(float(put_px / max(spot, 1e-6)) * 100.0, 2),
            "delta": round(float(delta), 4),
            "gamma": round(float(gamma), 5),
            "theta": round(float(theta_daily), 4),
            "vega": round(float(vega_1pct), 4),
            "vanna": round(float(vanna), 4),
        }


# simule une couverture put bsm-skew strictement auto-financee pilotee en continu par p2
def simulate_self_financed_put_hedge(
    spot_series: pd.Series,
    vix_series: pd.Series,
    p2_series: pd.Series,
    otm_pct: float = 0.05,
    maturity_days: int = 21,
    r: float = 0.03,
    q: float = 0.014,
) -> dict:
    dates = spot_series.index
    spot = spot_series.values.astype(float)
    vix = np.clip(vix_series.reindex(dates).ffill().bfill().values.astype(float) / 100.0, 0.10, 1.20)
    p2 = np.clip(p2_series.reindex(dates).ffill().fillna(0.0).values.astype(float), 0.0, 1.0)
    n = len(dates)

    unhedged = 100.0 * (spot / spot[0])
    hedged = np.zeros(n, dtype=float)
    hedged[0] = 100.0

    # suit le nombre d'unites d'actions et de contrats put dans un compte auto-finance
    shares = 100.0 / spot[0]
    put_units = 0.0
    put_strike = 0.0
    days_left = 0
    hedge_active = np.zeros(n, dtype=bool)
    total_premium_spent = 0.0

    for i in range(1, n):
        s_curr = spot[i]
        sig = vix[i]
        # la decision au jour i utilise uniquement la probabilite connue a i-1 (causal)
        p2_prev = p2[i - 1]
        hedge_ratio = float(np.clip((p2_prev - 0.35) / 0.45, 0.0, 1.0))

        curr_put = 0.0
        # reevalue le put existant et liquide a maturite ou sortie du regime de stress
        if put_units > 0.0:
            days_left -= 1
            t_rem = max(days_left / TRADING_DAYS, 0.0)
            curr_put = BlackScholesMerton.put_price(s_curr, put_strike, t_rem, r, sig, q=q, use_skew=True)
            if days_left <= 0 or hedge_ratio <= 0.05:
                half_spread = 0.012 + 0.03 * sig
                proceeds = put_units * curr_put * (1.0 - half_spread if days_left > 0 else 1.0)
                shares += proceeds / s_curr
                put_units = 0.0
                put_strike = 0.0
                days_left = 0
                curr_put = 0.0

        # ouvre une nouvelle protection auto-financee en reduisant les actions pour payer la prime
        if put_units == 0.0 and hedge_ratio > 0.05:
            days_left = max(int(maturity_days), 5)
            put_strike = s_curr * (1.0 - otm_pct)
            t_init = days_left / TRADING_DAYS
            curr_put = BlackScholesMerton.put_price(s_curr, put_strike, t_init, r, sig, q=q, use_skew=True)
            half_spread = 0.015 + 0.04 * sig
            eff_cost = curr_put * (1.0 + half_spread)

            # finance l'achat de puts sans levier gratuit : shares_new * s + units * eff_cost = shares * s
            desired_units = shares * hedge_ratio
            max_affordable = (shares * s_curr * 0.15) / max(eff_cost, 1e-6)
            put_units = min(desired_units, max_affordable)
            cost_dollars = put_units * eff_cost
            shares -= cost_dollars / s_curr
            total_premium_spent += cost_dollars

        hedged[i] = shares * s_curr + put_units * curr_put
        hedge_active[i] = put_units > 0.0

    # calcule le delta de drawdown maximal pour quantifier l'efficacite historique
    dd_unhedged = float(np.min(compute_drawdown(unhedged))) * 100.0
    dd_hedged = float(np.min(compute_drawdown(hedged))) * 100.0

    return {
        "dates": [d.strftime("%Y-%m-%d") for d in dates],
        "unhedged": [round(float(v), 2) for v in unhedged],
        "hedged": [round(float(v), 2) for v in hedged],
        "active_flags": [bool(f) for f in hedge_active],
        "active_pct_days": round(float(np.mean(hedge_active)) * 100.0, 1),
        "max_dd_unhedged_pct": round(dd_unhedged, 2),
        "max_dd_hedged_pct": round(dd_hedged, 2),
        "dd_reduction_pct": round(dd_hedged - dd_unhedged, 2),
        "total_premium_pts": round(float(total_premium_spent), 2),
    }


# construit le profil de payoff a echeance vs mi-vie et la surface spot x volatilite
def build_payoff_and_surface(
    spot: float, otm_pct: float = 0.05, maturity_days: int = 30, atm_vol: float = 0.18, r: float = 0.03, q: float = 0.014
) -> dict:
    strike = spot * (1.0 - otm_pct)
    t_full = maturity_days / TRADING_DAYS
    t_mid = max(maturity_days * 0.5 / TRADING_DAYS, 1.0 / TRADING_DAYS)
    init_put = BlackScholesMerton.put_price(spot, strike, t_full, r, atm_vol, q=q, use_skew=True)
    cost_ratio = init_put / max(spot, 1e-6)

    shocks = np.linspace(-0.25, 0.15, 41)
    unhedged_pnl = []
    hedged_exp = []
    hedged_mid = []
    for ds in shocks:
        s_new = spot * (1.0 + ds)
        # simule une hausse realiste de volatilite lors des baisses de spot
        vol_shock = np.clip(atm_vol + max(-ds, 0.0) * 0.85, 0.10, 1.10)
        p_exp = max(strike - s_new, 0.0)
        p_mid = BlackScholesMerton.put_price(s_new, strike, t_mid, r, vol_shock, q=q, use_skew=True)

        # portefeuille auto-finance : (1 - cost_ratio) en spot + 1 put par action
        u_ret = ds * 100.0
        h_exp = ((1.0 - cost_ratio) * (1.0 + ds) + (p_exp / spot) - 1.0) * 100.0
        h_mid = ((1.0 - cost_ratio) * (1.0 + ds) + (p_mid / spot) - 1.0) * 100.0
        unhedged_pnl.append(round(float(u_ret), 2))
        hedged_exp.append(round(float(h_exp), 2))
        hedged_mid.append(round(float(h_mid), 2))

    # matrice de valeur du put selon spot (-20% a +10%) et volatilite (12% a 50%)
    spot_grid = [-20, -15, -10, -5, 0, 5, 10]
    vol_grid = [12, 18, 25, 35, 50]
    z_mat = []
    for v_pct in vol_grid:
        row = []
        for s_pct in spot_grid:
            s_val = spot * (1.0 + s_pct / 100.0)
            px = BlackScholesMerton.put_price(s_val, strike, t_mid, r, v_pct / 100.0, q=q, use_skew=True)
            row.append(round(float((px - init_put) / spot * 100.0), 2))
        z_mat.append(row)

    return {
        "shocks_pct": [round(float(x * 100.0), 1) for x in shocks],
        "unhedged_pnl_pct": unhedged_pnl,
        "hedged_expiry_pct": hedged_exp,
        "hedged_midlife_pct": hedged_mid,
        "surface": {
            "spot_shocks": [f"{x:+d}%" for x in spot_grid],
            "vol_levels": [f"{v}%" for v in vol_grid],
            "put_pnl_pct_spot": z_mat,
        },
    }
