# moteur ml walk-forward purge avec calibration temporelle en ligne et zero fuite du futur
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.ensemble import (
    ExtraTreesClassifier,
    GradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score, log_loss
from sklearn.preprocessing import StandardScaler

from quant.features import compute_sample_weights
from quant.math_utils import normalize_weights, normalized_entropy

try:
    from xgboost import XGBClassifier
    HAS_XGB = True
except ImportError:
    HAS_XGB = False

try:
    from catboost import CatBoostClassifier
    HAS_CAT = True
except ImportError:
    HAS_CAT = False


# applique le temperature scaling sur les probabilites brutes pour ameliorer la calibration
def _apply_temperature(probs: np.ndarray, temperature: float) -> np.ndarray:
    logits = np.log(np.clip(probs, 1e-6, 1.0)) / max(float(temperature), 0.15)
    logits -= np.max(logits, axis=1, keepdims=True)
    exp_l = np.exp(logits)
    return exp_l / np.sum(exp_l, axis=1, keepdims=True)


# estime la temperature optimale minimisant le log-loss sur des predictions passees hors-echantillon
def _fit_temperature(raw_probs: np.ndarray, y_val: np.ndarray) -> float:
    if len(y_val) < 20 or len(np.unique(y_val)) < 2:
        return 1.0

    def obj(temp: float) -> float:
        cal = _apply_temperature(raw_probs, temp)
        return float(log_loss(y_val, cal, labels=[0, 1, 2]))

    res = minimize_scalar(obj, bounds=(0.40, 3.5), method="bounded")
    return float(res.x) if res.success else 1.0


# aligne les colonnes predict_proba sur les trois classes [0, 1, 2]
def _align_proba(model, x_scaled: np.ndarray) -> np.ndarray:
    raw = model.predict_proba(x_scaled)
    aligned = np.full((len(x_scaled), 3), 1e-6, dtype=float)
    for idx, cls in enumerate(model.classes_):
        if int(cls) in (0, 1, 2):
            aligned[:, int(cls)] = np.clip(raw[:, idx], 1e-6, 1.0)
    return aligned / aligned.sum(axis=1, keepdims=True)


# combine gradient boosting, extra trees et regression logistique l2 par vote probabiliste
class SoftVotingEnsemble:
    def __init__(self, random_state: int = 42):
        self.random_state = random_state
        self.members = []
        self.weights = np.array([0.40, 0.35, 0.25])

    # instancie les trois estimateurs complementaires (stochastic gb + extra trees + l2)
    def _make_members(self):
        return [
            GradientBoostingClassifier(
                n_estimators=55, max_depth=3, learning_rate=0.06,
                subsample=0.8, max_features="sqrt", min_samples_leaf=15, random_state=self.random_state,
            ),
            ExtraTreesClassifier(
                n_estimators=75, max_depth=5, min_samples_leaf=12,
                random_state=self.random_state, n_jobs=1,
            ),
            LogisticRegression(C=0.45, max_iter=350, random_state=self.random_state),
        ]

    # entraine chaque membre avec poids d'unicite
    def fit(self, x_tr: np.ndarray, y_tr: np.ndarray, sample_weight: np.ndarray | None = None):
        self.members = self._make_members()
        for m in self.members:
            m.fit(x_tr, y_tr, sample_weight=sample_weight)
        return self

    # retourne les probabilites individuelles de chaque membre
    def member_probas(self, x: np.ndarray) -> list[np.ndarray]:
        return [_align_proba(m, x) for m in self.members]

    # agrege les probabilites deja calculees de chaque membre selon les poids courants
    def aggregate_probas(self, member_probs: list[np.ndarray]) -> np.ndarray:
        out = np.zeros_like(member_probs[0], dtype=float)
        for w, mp in zip(self.weights, member_probs):
            out += w * mp
        return out / out.sum(axis=1, keepdims=True)

    # retourne les probabilites agregees sur les 3 regimes
    def predict_proba_aligned(self, x: np.ndarray) -> np.ndarray:
        return self.aggregate_probas(self.member_probas(x))


# detecteur de regimes de marche par validation walk-forward purgee
class WalkForwardRegimeDetector:
    def __init__(self, model_type: str = "ensemble", horizon: int = 20, embargo: int = 5):
        self.model_type = model_type
        self.horizon = horizon
        self.embargo = embargo

    # cree l'estimateur choisi selon la disponibilite des librairies
    def _build_estimator(self):
        if self.model_type == "ensemble":
            return SoftVotingEnsemble(random_state=42)
        if self.model_type == "xgb" and HAS_XGB:
            return XGBClassifier(
                n_estimators=70, max_depth=3, learning_rate=0.06,
                subsample=0.8, colsample_bytree=0.8, reg_lambda=2.0,
                eval_metric="mlogloss", random_state=42, verbosity=0, n_jobs=1,
            )
        if self.model_type == "cat" and HAS_CAT:
            return CatBoostClassifier(
                iterations=85, depth=4, learning_rate=0.06, l2_leaf_reg=5.0,
                verbose=0, random_seed=42, thread_count=1,
            )
        if self.model_type == "rf":
            return RandomForestClassifier(
                n_estimators=80, max_depth=5, min_samples_leaf=12, random_state=42, n_jobs=1,
            )
        if self.model_type == "et":
            return ExtraTreesClassifier(
                n_estimators=85, max_depth=5, min_samples_leaf=12, random_state=42, n_jobs=1,
            )
        if self.model_type == "logreg":
            return LogisticRegression(C=0.5, max_iter=350, random_state=42)
        return GradientBoostingClassifier(
            n_estimators=65, max_depth=3, learning_rate=0.06,
            subsample=0.8, max_features="sqrt", min_samples_leaf=15, random_state=42,
        )

    # standardise les features et entraine l'estimateur avec poids d'unicite
    def _fit_fold_model(self, x_tr: np.ndarray, y_tr: np.ndarray, ens_weights: np.ndarray):
        scaler = StandardScaler()
        x_tr_s = scaler.fit_transform(x_tr)
        w_tr = compute_sample_weights(y_tr, horizon=self.horizon)
        model = self._build_estimator()
        model.fit(x_tr_s, y_tr, sample_weight=w_tr)
        if isinstance(model, SoftVotingEnsemble):
            model.weights = ens_weights.copy()
        return scaler, model

    # unifie la prediction probabiliste entre estimateur simple et ensemble
    @staticmethod
    def _predict_raw(model, x_scaled: np.ndarray) -> np.ndarray:
        if isinstance(model, SoftVotingEnsemble):
            return model.predict_proba_aligned(x_scaled)
        return _align_proba(model, x_scaled)

    # calcule l'importance par permutation mda en un seul appel vectorise predict_proba
    def _fold_mda_batched(
        self, model, x_te_s: np.ndarray, y_te: np.ndarray, temperature: float, rng: np.random.Generator
    ) -> np.ndarray:
        n_obs, n_feat = x_te_s.shape
        if n_obs < 10 or len(np.unique(y_te)) < 2:
            return np.zeros(n_feat, dtype=float)
        base_p = _apply_temperature(self._predict_raw(model, x_te_s), temperature)
        base_loss = float(log_loss(y_te, base_p, labels=[0, 1, 2]))

        # empile toutes les copies permutees pour executer une seule inference vectorisee
        stacked = np.tile(x_te_s, (n_feat, 1))
        for j in range(n_feat):
            s_i = j * n_obs
            stacked[s_i : s_i + n_obs, j] = rng.permutation(x_te_s[:, j])
        all_p = _apply_temperature(self._predict_raw(model, stacked), temperature)

        deltas = np.zeros(n_feat, dtype=float)
        for j in range(n_feat):
            p_j = all_p[j * n_obs : (j + 1) * n_obs]
            deltas[j] = max(float(log_loss(y_te, p_j, labels=[0, 1, 2])) - base_loss, 0.0)
        return deltas

    # execute le walk-forward expansif purge avec calibration causale sur l'historique oos cumule
    def run_walk_forward(
        self,
        dataset_train: pd.DataFrame,
        all_features: pd.DataFrame,
        min_train_window: int = 240,
        test_step: int = 42,
    ) -> dict:
        feat_cols = [c for c in all_features.columns if c != "Target"]
        n_train = len(dataset_train)
        purge_gap = self.horizon + self.embargo
        eff_min_train = min(min_train_window, max(80, int(n_train * 0.35)))
        start_idx = eff_min_train + purge_gap

        # adapte le pas de reentrainement pour garder ~18-24 folds rapides et stables
        n_oos_span = max(n_train - start_idx, 1)
        eff_step = max(test_step, int(np.ceil(n_oos_span / 22.0)))

        probs = pd.DataFrame(np.nan, index=all_features.index, columns=["P0", "P1", "P2"])
        preds = pd.Series(np.nan, index=all_features.index, dtype=float)
        is_oos = pd.Series(False, index=all_features.index, dtype=bool)
        is_live_tail = pd.Series(False, index=all_features.index, dtype=bool)

        # accumule strictement les predictions oos brutes passees pour calibrer t* sans fuite
        past_oos_raw = []
        past_oos_y = []
        past_oos_end_pos = []
        past_member_raw = [[], [], []]
        ens_weights = np.array([0.40, 0.35, 0.25])
        current_temp = 1.0

        mda_sum = np.zeros(len(feat_cols), dtype=float)
        mda_folds = 0
        rng = np.random.default_rng(123)

        for idx in range(start_idx, n_train, eff_step):
            train_end = idx - purge_gap
            train_slice = dataset_train.iloc[:train_end]
            test_end = min(idx + eff_step, n_train)
            test_slice = dataset_train.iloc[idx:test_end]

            if len(train_slice) < 60 or len(test_slice) == 0:
                continue

            x_tr = train_slice[feat_cols].values
            y_tr = train_slice["Target"].values
            if len(np.unique(y_tr)) < 2:
                continue

            # met a jour temperature et poids d'ensemble a partir des seuls folds oos resolus (< train_end)
            resolved = [k for k, end_p in enumerate(past_oos_end_pos) if end_p <= train_end]
            if resolved:
                cal_raw = np.vstack([past_oos_raw[k] for k in resolved])
                cal_y = np.concatenate([past_oos_y[k] for k in resolved])
                current_temp = _fit_temperature(cal_raw, cal_y)
                if self.model_type == "ensemble" and len(cal_y) >= 30 and len(np.unique(cal_y)) >= 2:
                    m_losses = []
                    for m_i in range(3):
                        mp = np.vstack([past_member_raw[m_i][k] for k in resolved])
                        m_losses.append(max(float(log_loss(cal_y, mp, labels=[0, 1, 2])), 0.15))
                    inv_l = 1.0 / np.array(m_losses)
                    ens_weights = inv_l / inv_l.sum()

            scaler, model = self._fit_fold_model(x_tr, y_tr, ens_weights)
            x_te_s = scaler.transform(test_slice[feat_cols].values)
            if isinstance(model, SoftVotingEnsemble):
                m_probs = model.member_probas(x_te_s)
                p_raw = model.aggregate_probas(m_probs)
                for m_i in range(3):
                    past_member_raw[m_i].append(m_probs[m_i])
            else:
                p_raw = _align_proba(model, x_te_s)
            p_cal = _apply_temperature(p_raw, current_temp)

            probs.loc[test_slice.index, ["P0", "P1", "P2"]] = p_cal
            preds.loc[test_slice.index] = np.argmax(p_cal, axis=1)
            is_oos.loc[test_slice.index] = True

            # stocke les probabilites oos brutes de ce fold pour la calibration des folds futurs
            past_oos_raw.append(p_raw)
            past_oos_y.append(test_slice["Target"].values)
            past_oos_end_pos.append(test_end)

            mda_sum += self._fold_mda_batched(model, x_te_s, test_slice["Target"].values, current_temp, rng)
            mda_folds += 1

        # calibre la temperature live sur tous les folds oos resolus et entraine le modele final
        if past_oos_raw:
            live_temp = _fit_temperature(np.vstack(past_oos_raw), np.concatenate(past_oos_y))
        else:
            live_temp = current_temp

        live_scaler, live_model = self._fit_fold_model(
            dataset_train[feat_cols].values, dataset_train["Target"].values, ens_weights
        )

        # infere uniquement le live tail (dates recentes sans cible resolue)
        last_labeled_date = dataset_train.index[-1]
        tail_mask = all_features.index > last_labeled_date
        if tail_mask.any():
            x_tail_s = live_scaler.transform(all_features.loc[tail_mask, feat_cols].values)
            p_tail = _apply_temperature(self._predict_raw(live_model, x_tail_s), live_temp)
            probs.loc[tail_mask, ["P0", "P1", "P2"]] = p_tail
            preds.loc[tail_mask] = np.argmax(p_tail, axis=1)
            is_live_tail.loc[tail_mask] = True

        # evalue les metriques strictement sur les dates oos (exclut live tail et periode de chauffe)
        oos_dates = dataset_train.index[is_oos.reindex(dataset_train.index).fillna(False)]
        metrics, conf_mat, calib_curve = self._compute_oos_diagnostics(
            dataset_train.loc[oos_dates, "Target"].values,
            probs.loc[oos_dates, ["P0", "P1", "P2"]].values,
            preds.loc[oos_dates].astype(int).values,
        )

        # calcule la matrice de transition empirique et les durees de sejour
        trans_matrix, sojourn_days = self._compute_transition_matrix(
            preds.loc[is_oos | is_live_tail].dropna().astype(int).values
        )

        if mda_folds > 0 and mda_sum.sum() > 0:
            raw_imp = mda_sum / mda_sum.sum()
        else:
            raw_imp = self._fallback_importance(live_model, len(feat_cols))
        feat_imp = pd.Series(raw_imp, index=feat_cols).sort_values(ascending=True)

        # calcule l'entropie normalisee de shannon en [0, 1]
        entropy = pd.Series(normalized_entropy(probs[["P0", "P1", "P2"]].values, axis=1), index=all_features.index)

        first_oos_date = oos_dates[0] if len(oos_dates) > 0 else all_features.index[0]

        return {
            "preds": preds,
            "probs": probs,
            "entropy": entropy,
            "is_oos": is_oos,
            "is_live_tail": is_live_tail,
            "first_oos_date": first_oos_date,
            "feat_imp": feat_imp,
            "metrics": metrics,
            "confusion_matrix": conf_mat,
            "calibration_curve": calib_curve,
            "transition_matrix": trans_matrix,
            "sojourn_days": sojourn_days,
            "live_temperature": round(live_temp, 3),
        }

    # extrait une importance de repli si aucun fold mda n'a produit de signal positif
    @staticmethod
    def _fallback_importance(model, n_feat: int) -> np.ndarray:
        target = model.members[1] if isinstance(model, SoftVotingEnsemble) else model
        if hasattr(target, "feature_importances_"):
            return normalize_weights(target.feature_importances_)
        if hasattr(target, "coef_"):
            return normalize_weights(np.mean(np.abs(target.coef_), axis=0))
        return np.ones(n_feat, dtype=float) / n_feat

    # calcule brier score, brier skill score, log-loss, macro-f1, matrice de confusion et fiabilite
    @staticmethod
    def _compute_oos_diagnostics(y_true: np.ndarray, p_mat: np.ndarray, y_pred: np.ndarray):
        n = len(y_true)
        if n == 0:
            empty = {
                "accuracy": 0.0, "balanced_accuracy": 0.0, "macro_f1": 0.0,
                "brier_score": 1.0, "brier_skill_score": 0.0, "log_loss": 1.1,
                "crisis_recall": 0.0, "crisis_precision": 0.0, "n_oos_days": 0,
            }
            return empty, [[0, 0, 0]] * 3, {"pred_prob": [], "obs_freq": [], "counts": []}

        onehot = np.eye(3)[y_true]
        brier = float(np.mean(np.sum((p_mat - onehot) ** 2, axis=1)))
        clim = np.mean(onehot, axis=0, keepdims=True)
        brier_clim = float(np.mean(np.sum((clim - onehot) ** 2, axis=1)))
        bss = float(1.0 - brier / max(brier_clim, 1e-9))

        ll = float(log_loss(y_true, np.clip(p_mat, 1e-6, 1.0), labels=[0, 1, 2]))
        acc = float(np.mean(y_pred == y_true))
        bal_acc = float(balanced_accuracy_score(y_true, y_pred))
        mf1 = float(f1_score(y_true, y_pred, labels=[0, 1, 2], average="macro", zero_division=0))

        cm = confusion_matrix(y_true, y_pred, labels=[0, 1, 2])
        tp2 = int(cm[2, 2])
        rec2 = float(tp2 / max(int(cm[2, :].sum()), 1))
        prec2 = float(tp2 / max(int(cm[:, 2].sum()), 1))

        # construit la courbe de fiabilite multi-classe sur 8 intervalles de probabilite
        p_flat = p_mat.ravel()
        y_flat = onehot.ravel()
        edges = np.linspace(0.0, 1.0, 9)
        bin_pred, bin_obs, bin_counts = [], [], []
        for lo, hi in zip(edges[:-1], edges[1:]):
            mask = (p_flat >= lo) & (p_flat < hi if hi < 1.0 else p_flat <= hi)
            if mask.sum() >= 5:
                bin_pred.append(round(float(p_flat[mask].mean()), 4))
                bin_obs.append(round(float(y_flat[mask].mean()), 4))
                bin_counts.append(int(mask.sum()))

        metrics = {
            "accuracy": round(acc, 4),
            "balanced_accuracy": round(bal_acc, 4),
            "macro_f1": round(mf1, 4),
            "brier_score": round(brier, 4),
            "brier_skill_score": round(bss, 4),
            "log_loss": round(ll, 4),
            "crisis_recall": round(rec2, 4),
            "crisis_precision": round(prec2, 4),
            "n_oos_days": int(n),
        }
        calib = {"pred_prob": bin_pred, "obs_freq": bin_obs, "counts": bin_counts}
        return metrics, cm.tolist(), calib

    # estime la matrice de transition empirique avec lissage de laplace et duree moyenne de sejour
    @staticmethod
    def _compute_transition_matrix(seq: np.ndarray) -> tuple[list[list[float]], list[float]]:
        counts = np.full((3, 3), 0.5, dtype=float)
        for a, b in zip(seq[:-1], seq[1:]):
            if 0 <= a <= 2 and 0 <= b <= 2:
                counts[a, b] += 1.0
        trans = counts / counts.sum(axis=1, keepdims=True)
        sojourn = [round(float(1.0 / max(1.0 - trans[i, i], 0.02)), 1) for i in range(3)]
        return [[round(float(v), 4) for v in row] for row in trans], sojourn
