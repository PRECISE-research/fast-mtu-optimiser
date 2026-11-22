"""Port of matlab/runFitting.m -- loads every run_training_pipeline.py output
row from Results/<model>/discreteVariables/*.csv, fits the linear
surrogates (fitting/fit_linear_surrogates.py), and writes the deliverable
files in the same layout as the MATLAB pipeline's output:
  Results/<model>/LinearModels/MTU_muscle_coefficients.csv
  Results/<model>/LinearModels/pennAngles.csv
Kept as a separate step from run_training_pipeline.py so re-fitting (e.g.
after adding more samples) never requires rerunning the expensive
simulation pipeline.
"""
from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import opensim as osim
import pandas as pd

from config.leg_muscles import get_leg_muscle_names
from fitting.fit_linear_surrogates import fit_linear_surrogates
from fitting.plot_fit_quality import plot_fit_quality


def run_fitting(cfg):
    discrete_var_dir = os.path.join(cfg.output_dir, "discreteVariables")
    files = sorted(glob.glob(os.path.join(discrete_var_dir, "sample_*.csv")))
    if not files:
        raise FileNotFoundError(
            f"No sample_*.csv files found in {discrete_var_dir} -- run "
            f"run_training_pipeline first.")

    data_table = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    print(f"Loaded {len(data_table)} sample rows from {discrete_var_dir}.")

    ref_model = osim.Model(cfg.reference_model_path)
    ref_model.initSystem()
    muscle_names = get_leg_muscle_names(cfg, ref_model)

    mtu_table, residuals = fit_linear_surrogates(cfg, ref_model, data_table, muscle_names)

    out_dir = os.path.join(cfg.output_dir, "LinearModels")
    os.makedirs(out_dir, exist_ok=True)

    mtu_table_out = mtu_table.copy()
    mtu_table_out.index.name = "Row"
    mtu_table_out.to_csv(os.path.join(out_dir, "MTU_muscle_coefficients.csv"))

    angle_cols = [c for c in data_table.columns if c.endswith("_Angle")]
    penn_angles = data_table.iloc[[0]][angle_cols]
    penn_angles.to_csv(os.path.join(out_dir, "pennAngles.csv"), index=False)

    print(f"Wrote MTU_muscle_coefficients.csv ({len(mtu_table)} rows), pennAngles.csv")

    fopt_rows = [r for r in mtu_table.index if r.endswith("_Fopt")]
    tsl_rows = [r for r in mtu_table.index if r.endswith("_Tsl")]

    fopt_r2 = mtu_table.loc[fopt_rows, "R2"]
    tsl_r2 = mtu_table.loc[tsl_rows, "R2"]
    print(f"Mean R2: Fopt={fopt_r2.mean():.4f}, Tsl={tsl_r2.mean():.4f}")

    worst_fopt = fopt_r2.idxmin()
    worst_tsl = tsl_r2.idxmin()
    print(f"Worst Fopt fit: {worst_fopt[:-5]} (R2={fopt_r2.min():.4f})")
    print(f"Worst Tsl fit: {worst_tsl[:-4]} (R2={tsl_r2.min():.4f})")

    n_quad_fopt = int(mtu_table.loc[fopt_rows, "IsQuadratic"].sum())
    n_quad_tsl = int(mtu_table.loc[tsl_rows, "IsQuadratic"].sum())
    print(f"Muscles using quadratic terms (AIC-selected): "
          f"Fopt={n_quad_fopt}/{len(fopt_rows)}, Tsl={n_quad_tsl}/{len(tsl_rows)}")
    if n_quad_fopt > 0:
        quad_names = [r[:-5] for r in fopt_rows if mtu_table.loc[r, "IsQuadratic"]]
        print(f"  Fopt quadratic: {', '.join(quad_names)}")
    if n_quad_tsl > 0:
        quad_names = [r[:-4] for r in tsl_rows if mtu_table.loc[r, "IsQuadratic"]]
        print(f"  Tsl quadratic: {', '.join(quad_names)}")

    plot_fit_quality(residuals, fopt_rows, "Fopt", out_dir)
    plot_fit_quality(residuals, tsl_rows, "Tsl", out_dir)

    return mtu_table, residuals


if __name__ == "__main__":
    from config.config_rajagopal2023 import config_rajagopal2023

    run_fitting(config_rajagopal2023())
