# suite de tests : anti-look-ahead, invariants mathematiques, cache sqlite et routes api
import datetime
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from starlette.testclient import TestClient

from api.server import app
from db.repository import QuantRepository
from quant.data import DEFAULT_UNIVERSE, generate_markov_student_t
from quant.features import build_features_and_targets
from quant.ml_regime import WalkForwardRegimeDetector
from quant.options import BlackScholesMerton
from quant.pipeline import run_full_quant_pipeline
from quant.portfolio import (
    OPTIMIZER_KEYS,
    apply_stock_bond_protection,
    compute_adaptive_blend_weights,
    compute_optimizer_weights,
    compute_stock_bond_regime,
    compute_vol_risk_contrib,
    ledoit_wolf_cov,
)


# verifie les garanties quantitatives et les routes principales de l'application
class TestQuantEngine(unittest.TestCase):
    # verifie qu'une perturbation des prix futurs n'altere jamais les features ni les predictions passees
    def test_zero_lookahead_features_and_ml(self):
        df1, _ = generate_markov_student_t(DEFAULT_UNIVERSE, datetime.date(2019, 1, 1), datetime.date(2025, 12, 31), seed=7)
        df2 = df1.copy()
        cut_pos = len(df1) - 180
        cut_date = df1.index[cut_pos]

        # modifie brutalement les prix apres cut_date
        df2.iloc[cut_pos + 1 :] *= 1.45

        f1, dt1, _ = build_features_and_targets(df1)
        f2, dt2, _ = build_features_and_targets(df2)

        # toutes les features jusqu'a cut_date doivent etre strictement identiques
        common_past = f1.index[f1.index <= cut_date]
        np.testing.assert_allclose(f1.loc[common_past].values, f2.loc[common_past].values, rtol=0, atol=1e-12)

        # les predictions oos avant cut_date - horizon doivent etre identiques
        out1 = WalkForwardRegimeDetector("logreg").run_walk_forward(dt1, f1)
        out2 = WalkForwardRegimeDetector("logreg").run_walk_forward(dt2, f2)
        safe_date = df1.index[cut_pos - 65]
        mask_past = (out1["is_oos"]) & (out1["probs"].index <= safe_date)
        np.testing.assert_allclose(
            out1["probs"].loc[mask_past].values,
            out2["probs"].loc[mask_past].values,
            rtol=1e-6,
            atol=1e-6,
        )

    # verifie la somme a 1, les bornes max_weight et la decomposition d'euler des 5 optimiseurs
    def test_portfolio_optimizers_invariants(self):
        df, _ = generate_markov_student_t(DEFAULT_UNIVERSE, datetime.date(2022, 1, 1), datetime.date(2025, 12, 31), seed=11)
        rets = df[DEFAULT_UNIVERSE].pct_change().dropna().iloc[-252:]
        cov = ledoit_wolf_cov(rets)
        probs = np.array([0.55, 0.30, 0.15])
        max_w = 0.35

        for opt in OPTIMIZER_KEYS:
            for dyn in (False, True):
                w = compute_optimizer_weights(opt, rets, cov, probs, max_weight=max_w, dynamic=dyn)
                self.assertAlmostEqual(float(np.sum(w)), 1.0, places=5)
                self.assertTrue(np.all(w >= -1e-9))
                self.assertTrue(np.all(w <= max_w + 1e-4))
                rc = compute_vol_risk_contrib(w, cov)
                self.assertAlmostEqual(float(np.sum(rc)), 1.0, places=5)

    # verifie le detecteur de correlation spy/tlt et le basculement anti-choc taux hors de tlt
    def test_stock_bond_correlation_and_adaptive_blend(self):
        blend = compute_adaptive_blend_weights(np.array([0.75, 0.15, 0.10]))
        self.assertAlmostEqual(sum(blend.values()), 1.0, places=2)
        self.assertGreater(blend["bl_ml"], blend["min_cvar"])

        # simule une correlation positive spy/tlt (+0.65) et verifie la reduction de tlt vers shy/gld
        rng = np.random.default_rng(9)
        base = rng.normal(0, 0.01, 90)
        rets_pos = pd.DataFrame({
            "SPY": base,
            "TLT": 0.75 * base + rng.normal(0, 0.005, 90),
            "SHY": rng.normal(0.0001, 0.001, 90),
            "GLD": rng.normal(0.0002, 0.006, 90),
        })
        corr_v, mode = compute_stock_bond_regime(rets_pos)
        self.assertEqual(mode, "inflation_shock")
        self.assertGreater(corr_v, 0.20)
        w_in = np.array([0.30, 0.30, 0.20, 0.20])
        w_out = apply_stock_bond_protection(w_in, ["SPY", "TLT", "SHY", "GLD"], corr_v, max_weight=0.45)
        self.assertLess(w_out[1], w_in[1] * 0.6)
        self.assertAlmostEqual(float(np.sum(w_out)), 1.0, places=5)

    # verifie les bornes d'arbitrage et les signes des grecques black-scholes-merton
    def test_bsm_options_greeks(self):
        g = BlackScholesMerton.compute_greeks(spot=500.0, strike=475.0, t_days=30, r=0.03, atm_vol=0.20, q=0.014)
        self.assertGreater(g["put_price"], 0.0)
        self.assertGreaterEqual(g["skew_vol_pct"], g["atm_vol_pct"])
        self.assertTrue(-1.0 <= g["delta"] <= 0.0)
        self.assertGreater(g["gamma"], 0.0)
        self.assertGreater(g["vega"], 0.0)
        self.assertLess(g["theta"], 0.0)

    # verifie le pipeline complet et le cache local sqlite
    def test_pipeline_and_local_cache(self):
        with tempfile.TemporaryDirectory() as td:
            repo = QuantRepository(Path(td) / "unit.db")
            res = run_full_quant_pipeline(repo, force_demo=True, model_key="ensemble", optimizer_key="bl_ml")
            self.assertLess(res["meta"]["elapsed_sec"], 15.0)
            self.assertEqual(repo.count_runs(), 1)
            reloaded = repo.get_run_payload(res["meta"]["run_id"])
            self.assertEqual(reloaded["meta"]["run_id"], res["meta"]["run_id"])

    # verifie les routes http starlette et le service local de plotly.min.js
    def test_starlette_api_routes(self):
        client = TestClient(app)
        self.assertEqual(client.get("/").status_code, 200)
        r_plotly = client.get("/static/vendor/plotly.min.js")
        self.assertEqual(r_plotly.status_code, 200)
        self.assertGreater(len(r_plotly.content), 100_000)

        r_health = client.get("/api/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["status"], "ok")

        r_run = client.post("/api/run", json={"force_demo": True, "model_key": "logreg", "optimizer_key": "hrp", "save_to_db": True})
        self.assertEqual(r_run.status_code, 200)
        run_id = r_run.json()["meta"]["run_id"]

        self.assertEqual(client.get(f"/api/runs/{run_id}").status_code, 200)
        self.assertEqual(client.delete(f"/api/runs/{run_id}").status_code, 200)


if __name__ == "__main__":
    unittest.main()
