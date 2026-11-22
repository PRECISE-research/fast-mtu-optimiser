"""Port of matlab/scaling/generateLHSSamples.m.

NOTE on reproducibility across languages: this uses scipy.stats.qmc.LatinHypercube,
which is NOT the same algorithm as MATLAB's lhsdesign -- for the same
cfg.rng_seed the two will draw a *different* (but equally valid, still
per-column-stratified) set of samples. This only matters if you need the
Python pipeline to regenerate the exact same training set MATLAB already
did; it doesn't affect correctness of the pipeline itself (see python/README.md's
verification section, which instead re-fits the *existing* MATLAB-generated
samples to check the fitting code, and cross-checks the optimizer directly
on shared hand-picked scale-factor rows).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import qmc


def generate_lhs_samples(cfg) -> pd.DataFrame:
    """Draw cfg.N samples via one joint Latin Hypercube over
    cfg.model_size_range plus every column in cfg.sample_column_order (the
    body scale factors), mapped to cfg.ranges. Each sample's final per-body
    scale factor = modelSize * (relative value drawn from that body's
    cfg.ranges entry) -- see config_rajagopal2023.py's `ranges` comment for
    the full explanation.

    Returns a DataFrame with columns SampleID, ModelSize,
    <cfg.sample_column_order> (the final, already-multiplied scale factors --
    this is what scale_model_manual.py and everything downstream consumes).
    """
    model_size_range = cfg.model_size_range if cfg.model_size_range else (1.0, 1.0)

    relative_cols = list(cfg.sample_column_order)
    n_relative = len(relative_cols)
    n_cols = n_relative + 1

    sampler = qmc.LatinHypercube(d=n_cols, seed=cfg.rng_seed)
    unit_samples = sampler.random(cfg.N)  # N x n_cols, each column ~ uniform(0,1), stratified

    raw = np.zeros((cfg.N, n_cols))
    lo, hi = model_size_range
    raw[:, 0] = lo + unit_samples[:, 0] * (hi - lo)
    for c, col in enumerate(relative_cols):
        r_lo, r_hi = cfg.ranges[col]
        raw[:, c + 1] = r_lo + unit_samples[:, c + 1] * (r_hi - r_lo)

    model_size = raw[:, 0]
    relative_factors = raw[:, 1:]
    final_scale_factors = relative_factors * model_size[:, None]  # broadcast modelSize across columns

    data = {"SampleID": np.arange(1, cfg.N + 1, dtype=int), "ModelSize": model_size}
    for c, col in enumerate(relative_cols):
        data[col] = final_scale_factors[:, c]

    return pd.DataFrame(data)
