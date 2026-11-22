"""Cross-check 2 (see python/README.md "Verification against MATLAB"):
runs the full deployment step -- scale-factor recovery (OpenSim API) +
regression application + Handsfield strength scaling -- through BOTH
languages on independent copies of matlab/scaled_test.osim, then diffs the
resulting changeReport.txt files (same fixed-width format on both sides:
Muscle, Prop, %Change, Original, Optimised).

Requires: MATLAB on PATH (this machine has R2023a with the OpenSim MATLAB
API already set up) and the mtu-surrogates-opensim conda env.

Usage:
    conda run -n mtu-surrogates-opensim python verify_deployment_against_matlab.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deployment.optimised_model_mtu import optimised_model_mtu

PROJECT_ROOT = Path(__file__).resolve().parents[2]
VERIFY_DIR = Path(__file__).resolve().parent / "_verify_deploy"
# Set the MATLAB_EXE environment variable to point at your MATLAB; otherwise
# `matlab` on PATH is used, falling back to the default R2023a Windows install.
MATLAB_EXE = (os.environ.get("MATLAB_EXE")
              or shutil.which("matlab")
              or r"C:\Program Files\MATLAB\R2023a\bin\matlab.exe")


def _parse_change_report(path: Path) -> dict[tuple[str, str], tuple[float, float]]:
    """Returns {(muscle, prop): (original, optimised)}."""
    out: dict[tuple[str, str], tuple[float, float]] = {}
    lines = path.read_text().splitlines()
    for line in lines[2:]:  # skip the two header lines
        if not line.strip():
            continue
        tokens = line.split()
        if len(tokens) < 4:
            continue
        muscle, prop = tokens[0], tokens[1]
        try:
            new_val = float(tokens[-1])
            orig_val = float(tokens[-2])
        except ValueError:
            continue
        out[(muscle, prop)] = (orig_val, new_val)
    return out


def main():
    if VERIFY_DIR.exists():
        shutil.rmtree(VERIFY_DIR)
    VERIFY_DIR.mkdir(parents=True)

    src = PROJECT_ROOT / "matlab" / "scaled_test.osim"
    matlab_input = VERIFY_DIR / "matlab_input.osim"
    python_input = VERIFY_DIR / "python_input.osim"
    shutil.copyfile(src, matlab_input)
    shutil.copyfile(src, python_input)

    print("=== Running MATLAB side (matlab/deployment/optimisedModelMTU.m) ===")
    matlab_script = Path(__file__).resolve().parent / "matlab_verify_deployment.m"
    result = subprocess.run(
        [MATLAB_EXE, "-batch", f"run('{matlab_script.as_posix()}')"],
        capture_output=True, text=True, timeout=600)
    print(result.stdout[-3000:])
    if result.returncode != 0 or "MATLAB_VERIFY_DONE" not in result.stdout:
        print(result.stderr[-3000:])
        raise RuntimeError("MATLAB deployment run failed -- see output above.")

    print("\n=== Running Python side (deployment/optimised_model_mtu.py) ===")
    optimised_model_mtu(str(python_input), "Raja", height=1.75, mass=97.8,
                         opt_mtu=True, scale_strength=True, plot_results=False)

    matlab_report = VERIFY_DIR / "matlab_input_optN12_strengthAdj_diagnostics" / "changeReport.txt"
    python_report = VERIFY_DIR / "python_input_optN12_strengthAdj_diagnostics" / "changeReport.txt"
    if not matlab_report.is_file():
        raise FileNotFoundError(f"MATLAB change report not found: {matlab_report}")
    if not python_report.is_file():
        raise FileNotFoundError(f"Python change report not found: {python_report}")

    matlab_vals = _parse_change_report(matlab_report)
    python_vals = _parse_change_report(python_report)

    common = sorted(set(matlab_vals) & set(python_vals))
    missing = set(matlab_vals) - set(python_vals)
    extra = set(python_vals) - set(matlab_vals)
    print(f"\nRow match: {len(common)} common, {len(missing)} missing from python, {len(extra)} extra in python")
    if missing:
        print("  MISSING:", sorted(missing)[:20])
    if extra:
        print("  EXTRA:", sorted(extra)[:20])

    print(f"\n{'muscle':16s} {'prop':6s} {'orig_rel_diff':>14s} {'opt_rel_diff':>14s}")
    max_rel_orig = 0.0
    max_rel_opt = 0.0
    worst = None
    for key in common:
        ml_orig, ml_opt = matlab_vals[key]
        py_orig, py_opt = python_vals[key]
        rel_orig = abs(ml_orig - py_orig) / max(abs(ml_orig), 1e-9)
        rel_opt = abs(ml_opt - py_opt) / max(abs(ml_opt), 1e-9)
        if rel_opt > max_rel_opt:
            max_rel_opt = rel_opt
            worst = key
        max_rel_orig = max(max_rel_orig, rel_orig)

    print(f"Max relative diff in ORIGINAL (before) values: {max_rel_orig:.3e} (should be ~0 -- both read the same input)")
    print(f"Max relative diff in OPTIMISED (after) values: {max_rel_opt:.3e} (worst at {worst})")

    if max_rel_opt < 1e-3 and not missing and not extra:
        print("\nPASS: Python deployment output matches MATLAB to within 1e-3 relative.")
    else:
        print("\nREVIEW NEEDED: see mismatches above.")


if __name__ == "__main__":
    main()
