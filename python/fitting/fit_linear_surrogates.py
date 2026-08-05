"""Port of matlab/fitting/fitLinearSurrogates.m."""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm

from fitting.relevant_scale_columns import get_relevant_scale_columns

# Burnham & Anderson (2002) "substantial support" cutoff -- quadratic terms
# are only added when they improve AIC by more than this, not by default.
AIC_IMPROVEMENT_THRESHOLD = 2.0


def _fit_with_model_selection(X: np.ndarray, y: np.ndarray, aic_threshold: float = AIC_IMPROVEMENT_THRESHOLD):
    """Fits linear and linear+quadratic (squared term per column of X, no
    cross terms) models and picks quadratic only if its AIC beats linear's
    by more than aic_threshold. statsmodels' OLS.aic uses the same Gaussian
    -2*logLikelihood + 2*k convention as MATLAB's fitlm ModelCriterion.AIC
    (cross-checked in python/tests/verify_fitting_against_matlab.py)."""
    X_lin = sm.add_constant(np.asarray(X, dtype=float), has_constant="add")
    lm_linear = sm.OLS(y, X_lin).fit()

    X_quad = sm.add_constant(np.hstack([X, np.asarray(X, dtype=float) ** 2]), has_constant="add")
    lm_quad = sm.OLS(y, X_quad).fit()

    aic_linear = lm_linear.aic
    aic_quadratic = lm_quad.aic

    is_quadratic = (aic_linear - aic_quadratic) > aic_threshold
    chosen = lm_quad if is_quadratic else lm_linear
    return chosen, is_quadratic, aic_linear, aic_quadratic


def fit_linear_surrogates(cfg, ref_model, data_table: pd.DataFrame, muscle_names: list[str]):
    """Generalizes to any muscle set: relevant predictors are derived per
    muscle from the model itself via fitting/relevant_scale_columns.py.

    Fits OptimalFiberLength (Fopt) and TendonSlackLength (Tsl) only --
    strength (MaxIsometricForce) is a closed-form calculation, not fit here
    (see strength/scale_strength_handsfield.py).

    data_table: one row per sample, must contain every
    cfg.sample_column_order column (pelvis_X..foot_r) plus, per muscle,
    <name>_Fopt, <name>_Tsl columns (see extraction/extract_muscle_params.py).

    Returns:
      mtu_table : DataFrame indexed by row name (<muscle>_Fopt, <muscle>_Tsl),
                  columns Intercept, <scale_column_order>, <scale_column_order>_sq,
                  IsQuadratic, AIC_linear, AIC_quadratic, RMSE, R2.
      residuals : dict, same row-name keys as mtu_table -> per-sample
                  residual ndarray (actual - predicted, native units) from
                  whichever model (linear or quadratic) was actually selected.
    """
    full_scale_cols = list(cfg.scale_column_order)
    n_scale = len(full_scale_cols)
    sq_cols = [c + "_sq" for c in full_scale_cols]

    mtu_var_names = (["Intercept"] + full_scale_cols + sq_cols +
                      ["IsQuadratic", "AIC_linear", "AIC_quadratic", "RMSE", "R2"])

    rows: dict[str, list[float]] = {}
    residuals: dict[str, np.ndarray] = {}

    for muscle_name in muscle_names:
        rel_cols = get_relevant_scale_columns(cfg, ref_model, muscle_name)
        rel_idx = [full_scale_cols.index(c) for c in rel_cols]

        X = data_table[rel_cols].to_numpy(dtype=float)

        for out_suffix in ("Fopt", "Tsl"):
            out_name = f"{muscle_name}_{out_suffix}"
            y = data_table[out_name].to_numpy(dtype=float)

            lm, is_quad, aic_lin, aic_quad = _fit_with_model_selection(X, y)
            coeffs = np.asarray(lm.params)  # [intercept, rel-linear..., rel-quad... if is_quad]

            padded_scale = np.zeros(n_scale)
            padded_scale_sq = np.zeros(n_scale)
            n_rel = len(rel_idx)
            padded_scale[rel_idx] = coeffs[1:1 + n_rel]
            if is_quad:
                padded_scale_sq[rel_idx] = coeffs[1 + n_rel:1 + 2 * n_rel]

            resid = np.asarray(lm.resid)
            rmse = float(np.sqrt(lm.mse_resid))  # matches MATLAB LinearModel.RMSE = sqrt(SSE/DFE)
            r2 = float(lm.rsquared)

            rows[out_name] = (
                [float(coeffs[0])] + list(padded_scale) + list(padded_scale_sq) +
                [float(is_quad), float(aic_lin), float(aic_quad), rmse, r2]
            )
            residuals[out_name] = resid

    mtu_table = pd.DataFrame.from_dict(rows, orient="index", columns=mtu_var_names)
    return mtu_table, residuals
