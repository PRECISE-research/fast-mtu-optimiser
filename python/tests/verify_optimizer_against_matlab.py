"""Cross-check 3 (see python/README.md "Verification against MATLAB"):
scales models/RajagopalLaiUhlrich2023.osim with the same 3 hand-picked
scale-factor rows as tests/matlab_verify_optimizer.m via
scaling/scale_model_manual.py + optimizer/optim_muscle_params_cached.py, and
diffs the resulting per-muscle OptimalFiberLength/TendonSlackLength against
that MATLAB script's output. Validates the OpenSim-API-heavy core of the
pipeline (manual body scaling, joint/DOF grouping, grid sampling +
equilibrateMuscles, the least-squares/NNLS/proportional-tendon fallback)
independent of the fitting/deployment layers already covered by cross-checks
1 and 2.

Requires: MATLAB on PATH and the mtu-surrogates-opensim conda env.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from config.config_rajagopal2023 import config_rajagopal2023
from optimizer.build_reference_cache import build_reference_cache
from optimizer.optim_muscle_params_cached import optim_muscle_params_cached
from scaling.scale_model_manual import scale_model_manual

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent / "_verify_optimizer"
# Set the MATLAB_EXE environment variable to point at your MATLAB; otherwise
# `matlab` on PATH is used, falling back to the default R2023a Windows install.
MATLAB_EXE = (os.environ.get("MATLAB_EXE")
              or shutil.which("matlab")
              or r"C:\Program Files\MATLAB\R2023a\bin\matlab.exe")

# Must exactly match tests/matlab_verify_optimizer.m's `rows` struct array.
# Trimmed to 1 row -- see that file's comment: a long single MATLAB -batch
# session doing repeated heavy OpenSim JNI calls was observed to crash
# MATLAB's JVM, unrelated to the Python port itself.
ROWS = [
    {"SampleID": 1, "pelvis_X": 1.10, "pelvis_Y": 0.95, "pelvis_Z": 1.05,
     "femur_r": 1.15, "tibia_r": 1.05, "foot_r": 0.97},
]


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=== Running MATLAB side (scaleModelManual.m + optimMuscleParams_cached.m) ===")
    matlab_script = Path(__file__).resolve().parent / "matlab_verify_optimizer.m"
    result = subprocess.run(
        [MATLAB_EXE, "-batch", f"run('{matlab_script.as_posix()}')"],
        capture_output=True, text=True, timeout=3600)
    print(result.stdout[-3000:])
    if result.returncode != 0 or "MATLAB_OPTIMIZER_VERIFY_DONE" not in result.stdout:
        print(result.stderr[-3000:])
        raise RuntimeError("MATLAB optimizer run failed -- see output above.")

    print("\n=== Running Python side (scale_model_manual.py + optim_muscle_params_cached.py) ===")
    cfg = config_rajagopal2023()
    ref_cache = build_reference_cache(cfg)

    overall_max_rel = 0.0
    for i, row in enumerate(ROWS, start=1):
        tmp_model_path = str(OUT_DIR / f"python_scaled_{i}.osim")
        scale_model_manual(cfg, row, tmp_model_path)
        opt_model, sim_info = optim_muscle_params_cached(ref_cache, tmp_model_path)

        py_result = pd.DataFrame({
            "muscleNames": sim_info["colheader"],
            "OFL": [v[0] for v in sim_info["LmOptLts_opt"]],
            "TSL": [v[1] for v in sim_info["LmOptLts_opt"]],
        }).set_index("muscleNames")

        matlab_result = pd.read_csv(OUT_DIR / f"matlab_result_{i}.csv").set_index("muscleNames")

        common = py_result.index.intersection(matlab_result.index)
        missing = set(matlab_result.index) - set(py_result.index)
        extra = set(py_result.index) - set(matlab_result.index)

        ofl_rel = ((py_result.loc[common, "OFL"] - matlab_result.loc[common, "OFL"]).abs()
                   / matlab_result.loc[common, "OFL"].abs())
        tsl_rel = ((py_result.loc[common, "TSL"] - matlab_result.loc[common, "TSL"]).abs()
                   / matlab_result.loc[common, "TSL"].abs())

        max_ofl_rel = ofl_rel.max()
        max_tsl_rel = tsl_rel.max()
        overall_max_rel = max(overall_max_rel, max_ofl_rel, max_tsl_rel)

        print(f"\nSample row {i}: {len(common)} muscles common, {len(missing)} missing, {len(extra)} extra")
        print(f"  Max relative OFL diff: {max_ofl_rel:.3e} (muscle: {ofl_rel.idxmax()})")
        print(f"  Max relative TSL diff: {max_tsl_rel:.3e} (muscle: {tsl_rel.idxmax()})")

    print(f"\nOverall max relative OFL/TSL difference across all sample rows: {overall_max_rel:.3e}")
    if overall_max_rel < 1e-4:
        print("PASS: optimizer output matches MATLAB to within 1e-4 relative "
              "(same tolerance matlab/optimizer/validateOptimizer.m uses).")
    else:
        print("REVIEW NEEDED: see per-row output above.")


if __name__ == "__main__":
    main()
