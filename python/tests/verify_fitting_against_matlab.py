"""Cross-check 1 (see python/README.md "Verification against MATLAB"):
feeds the Python fitting code (fitting/fit_linear_surrogates.py) the exact,
already-committed MATLAB-generated training samples
(Results/Rajagopal2023/discreteVariables/sample_*.csv) and diffs the
resulting coefficients against the already-committed MATLAB-fit output
(Results/Rajagopal2023/LinearModels/MTU_muscle_coefficients.csv). Both fit
the exact same rows, so this isolates and validates just the regression /
AIC-model-selection logic (statsmodels OLS vs MATLAB fitlm), independent of
any OpenSim/optimizer/sampling code.

Needs the OpenSim Python API only to read joint topology (which joints each
muscle spans, to know which columns are "relevant" -- the model itself never
gets scaled or optimized here).
"""
from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import opensim as osim
import pandas as pd

from config.config_rajagopal2023 import config_rajagopal2023
from config.leg_muscles import get_leg_muscle_names
from fitting.fit_linear_surrogates import fit_linear_surrogates


def main():
    cfg = config_rajagopal2023()

    discrete_var_dir = os.path.join(cfg.output_dir, "discreteVariables")
    files = sorted(glob.glob(os.path.join(discrete_var_dir, "sample_*.csv")))
    print(f"Found {len(files)} MATLAB-generated sample files in {discrete_var_dir}")
    data_table = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)

    ref_model = osim.Model(cfg.reference_model_path)
    ref_model.initSystem()
    muscle_names = get_leg_muscle_names(cfg, ref_model)

    mtu_table, _residuals = fit_linear_surrogates(cfg, ref_model, data_table, muscle_names)

    matlab_path = os.path.join(cfg.output_dir, "LinearModels", "MTU_muscle_coefficients.csv")
    matlab_table = pd.read_csv(matlab_path, index_col=0)
    print(f"Loaded MATLAB-fit coefficients from {matlab_path} ({len(matlab_table)} rows)")

    common_rows = [r for r in matlab_table.index if r in mtu_table.index]
    missing = set(matlab_table.index) - set(mtu_table.index)
    extra = set(mtu_table.index) - set(matlab_table.index)
    print(f"Row match: {len(common_rows)}/{len(matlab_table.index)} common, "
          f"{len(missing)} missing from Python, {len(extra)} extra in Python")
    if missing:
        print("  MISSING:", sorted(missing))
    if extra:
        print("  EXTRA:", sorted(extra))

    compare_cols = [c for c in matlab_table.columns if c in mtu_table.columns and c != "IsQuadratic"]

    worst = {}
    n_quad_mismatch = 0
    for row in common_rows:
        py_row = mtu_table.loc[row]
        ml_row = matlab_table.loc[row]

        if bool(py_row["IsQuadratic"]) != bool(ml_row["IsQuadratic"]):
            n_quad_mismatch += 1
            print(f"  IsQuadratic MISMATCH at {row}: python={bool(py_row['IsQuadratic'])} "
                  f"matlab={bool(ml_row['IsQuadratic'])} "
                  f"(AIC_lin-AIC_quad: py={py_row['AIC_linear']-py_row['AIC_quadratic']:.3f}, "
                  f"ml={ml_row['AIC_linear']-ml_row['AIC_quadratic']:.3f})")

        for col in compare_cols:
            diff = abs(float(py_row[col]) - float(ml_row[col]))
            denom = max(abs(float(ml_row[col])), 1e-9)
            rel = diff / denom
            key = col
            if key not in worst or rel > worst[key][0]:
                worst[key] = (rel, diff, row)

    print(f"\nIsQuadratic selection mismatches: {n_quad_mismatch}/{len(common_rows)}")
    print("\nWorst per-column relative differences (python vs matlab):")
    print(f"{'column':16s} {'max_rel_diff':>14s} {'abs_diff':>14s}  worst_row")
    for col, (rel, diff, row) in sorted(worst.items(), key=lambda kv: -kv[1][0]):
        print(f"{col:16s} {rel:14.6e} {diff:14.6e}  {row}")

    r2_diff = (mtu_table.loc[common_rows, "R2"] - matlab_table.loc[common_rows, "R2"]).abs()
    print(f"\nMax |R2 diff|: {r2_diff.max():.3e}, mean: {r2_diff.mean():.3e}")

    max_rel = max(v[0] for v in worst.values())
    print(f"\nOverall max relative coefficient difference: {max_rel:.3e}")
    if max_rel < 1e-3 and n_quad_mismatch == 0:
        print("PASS: fitting logic matches MATLAB to within 1e-3 relative, IsQuadratic selection identical.")
    else:
        print("REVIEW NEEDED: see mismatches above.")


if __name__ == "__main__":
    main()
