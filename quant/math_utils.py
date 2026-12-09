# utilitaires mathematiques partages entre les modules quantitatifs
import numpy as np
import pandas as pd


# normalise un vecteur positif pour garantir une somme unitaire sans division par zero
def normalize_weights(vec) -> np.ndarray:
    arr = np.asarray(vec, dtype=float)
    return arr / max(float(np.sum(arr)), 1e-9)


# calcule l'entropie de shannon normalisee dans [0, 1] sur l'axe des classes
def normalized_entropy(probs, axis: int = -1):
    p = np.asarray(probs, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return -np.sum(p * np.log(np.clip(p, 1e-9, 1.0)), axis=axis) / np.log(p.shape[axis])


# calcule la serie de drawdown relatif depuis le plus haut cumule
def compute_drawdown(wealth) -> np.ndarray:
    w = np.asarray(wealth, dtype=float)
    peaks = np.maximum.accumulate(w)
    return w / np.maximum(peaks, 1e-12) - 1.0


# calcule la var et la cvar empiriques sur un vecteur de pertes
def compute_var_cvar(losses, alpha: float = 0.95) -> tuple[float, float]:
    arr = np.asarray(losses, dtype=float)
    var = float(np.quantile(arr, alpha))
    tail = arr[arr >= var]
    cvar = float(np.mean(tail)) if len(tail) > 0 else 0.0
    return var, cvar


# convertit une matrice de covariance en matrice de correlation a diagonale unitaire
def cov_to_corr(cov: np.ndarray) -> np.ndarray:
    std = np.sqrt(np.maximum(np.diag(cov), 1e-10))
    corr = np.clip(cov / np.outer(std, std), -1.0, 1.0)
    np.fill_diagonal(corr, 1.0)
    return corr


# estime les rendements esperes annualises avec retrecissement bayes-stein vers la moyenne
def shrunk_expected_returns(returns: pd.DataFrame, shrink: float = 0.35) -> np.ndarray:
    raw_mu = np.asarray(returns.mean().values, dtype=float) * 252.0
    return (1.0 - shrink) * raw_mu + shrink * float(np.mean(raw_mu))


# tire des rendements multivaries student-t correles a partir d'un facteur de cholesky
def sample_student_t_shocks(
    rng: np.random.Generator, mu: np.ndarray, chol: np.ndarray, nu: float, n_samples: int
) -> np.ndarray:
    z = rng.standard_normal((n_samples, chol.shape[0]))
    chi = rng.chisquare(nu, size=(n_samples, 1))
    t_scale = np.sqrt((nu - 2.0) / chi)
    return mu + (z @ chol.T) * t_scale


# decompose exactement la cvar empirique par actif selon le theoreme d'euler (tasche)
def euler_cvar_decomposition(
    weights: np.ndarray, asset_returns: np.ndarray, alpha: float = 0.95
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    w = np.asarray(weights, dtype=float)
    vals = np.asarray(asset_returns, dtype=float)
    losses = -(vals @ w)
    var_cut = float(np.quantile(losses, alpha))
    tail_mask = losses >= var_cut
    if not np.any(tail_mask):
        zeros = np.zeros_like(w)
        return zeros, zeros, w.copy()
    mcvar = -np.mean(vals[tail_mask], axis=0)
    ccvar = w * mcvar
    denom = float(np.sum(ccvar))
    shares = ccvar / denom if abs(denom) >= 1e-9 else w.copy()
    return mcvar, ccvar, shares
