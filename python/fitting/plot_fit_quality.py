"""Port of matlab/fitting/plotFitQuality.m (matplotlib boxplot + jittered
scatter standing in for MATLAB's boxchart+swarmchart -- a diagnostic plot,
not something requiring pixel-for-pixel or numeric parity with the MATLAB
version)."""
from __future__ import annotations

import os

import numpy as np


def plot_fit_quality(residuals: dict[str, np.ndarray], row_names: list[str], variable_name: str, out_dir: str) -> str:
    """One figure per variable: a box plot per muscle, aligned along the
    x-axis, showing the distribution of that muscle's regression residuals
    (actual - predicted, native units) across every training sample, with
    the individual per-sample residuals scattered on top.

    residuals: dict from fit_linear_surrogates.py (row name -> per-sample
    residual ndarray). row_names: the subset of keys to plot (e.g. every key
    ending in '_Fopt'), in the order they should appear along the x-axis.
    Saves out_dir/<variable_name>_fitQuality.png.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    suffix = f"_{variable_name}"
    muscle_names = [rn[: -len(suffix)] if rn.endswith(suffix) else rn for rn in row_names]
    data = [np.asarray(residuals[rn]) for rn in row_names]

    fig_width = max(9.0, 0.35 * len(row_names))
    fig, ax = plt.subplots(figsize=(fig_width, 5))

    ax.boxplot(data, tick_labels=muscle_names, showfliers=False, patch_artist=True,
               boxprops=dict(facecolor=(0.6, 0.6, 0.9)), medianprops=dict(color="black"))

    rng = np.random.default_rng(0)
    for i, r in enumerate(data, start=1):
        jitter = (rng.random(len(r)) - 0.5) * 0.6
        ax.scatter(np.full(len(r), i) + jitter, r, s=10, color=(0.2, 0.2, 0.6), alpha=0.5)

    ax.axhline(0, color="k", linestyle="--")
    ax.set_ylabel(f"{variable_name} residual (actual - predicted)")
    n_samples = len(data[0]) if data else 0
    ax.set_title(f"{variable_name} per-sample fit error by muscle (n={n_samples} samples/muscle)")
    plt.setp(ax.get_xticklabels(), rotation=90)

    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{variable_name}_fitQuality.png")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"Wrote {out_path}")
    return out_path
