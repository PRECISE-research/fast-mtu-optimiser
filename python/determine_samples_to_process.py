"""Port of matlab/determineSamplesToProcess.m."""
from __future__ import annotations

import os
import warnings

import pandas as pd


def determine_samples_to_process(cfg, T: pd.DataFrame, mode: str = "resume"):
    """Given the full LHS sample table T (from scaling/lhs_samples.py) and a
    mode, returns which SampleIDs still need scale->optimize->extract run.

    mode = 'recreate': every SampleID in T (ignores whatever's on disk).
    mode = 'resume': SampleIDs whose sample_<id>.csv does NOT already exist,
      OR exists but its recorded scale-factor columns don't match what T
      says for that SampleID right now -- guards against silently mixing
      samples from an earlier run with a different cfg.N/rng_seed/ranges/
      model_size_range.

    Returns (sample_ids_to_process, resumed_count, stale_count).
    """
    if mode == "recreate":
        return list(T["SampleID"]), 0, 0

    if mode != "resume":
        raise ValueError(f"mode must be 'resume' or 'recreate', got '{mode}'.")

    discrete_var_dir = os.path.join(cfg.output_dir, "discreteVariables")

    to_process: list[int] = []
    resumed_count = 0
    stale_count = 0
    for _, sample_row in T.iterrows():
        sample_id = int(sample_row["SampleID"])
        existing_file = os.path.join(discrete_var_dir, f"sample_{sample_id}.csv")
        if not os.path.isfile(existing_file):
            to_process.append(sample_id)
            continue

        existing_row = pd.read_csv(existing_file)
        consistent = True
        for col in cfg.scale_column_order:
            if col not in existing_row.columns or abs(existing_row[col].iloc[0] - sample_row[col]) > 1e-9:
                consistent = False
                break

        if consistent:
            resumed_count += 1
        else:
            warnings.warn(
                f"Sample {sample_id} exists but its recorded scale factors don't match "
                f"the current config (cfg.N/rng_seed/ranges/model_size_range may have "
                f"changed since it was generated) -- regenerating it.")
            to_process.append(sample_id)
            stale_count += 1

    return to_process, resumed_count, stale_count
