"""Port of matlab/deployment/optimisedModelMTU.m -- see that file's header
comment for full behavior docs (output filename convention, both-legs
mirroring, change report, ROM plotting); identical here, just backed by the
OpenSim Python API instead of OpenSim's MATLAB API. Unlike
minimalDeployment/python/optimise_model_mtu.py (which edits the .osim as
XML and therefore cannot simulate), this version CAN produce the diagnostic
ROM/normalized-fiber-length plots (plot_results=True), since it has the
real OpenSim API available.
"""
from __future__ import annotations

import datetime
import math
import os

import numpy as np
import opensim as osim
import pandas as pd

from config.config_catelli import config_catelli
from config.config_gait2392 import config_gait2392
from config.config_rajagopal2023 import config_rajagopal2023
from config.leg_muscles import get_leg_muscle_names
from deployment.infer_scale_factors import infer_scale_factors
from optimizer.group_muscles_by_joints import group_muscles_by_joints
from strength.scale_strength_handsfield import muscle_names_with_handsfield_row, scale_strength_handsfield


def optimised_model_mtu(scaled_model, model_type: str, height: float | None = None,
                         mass: float | None = None, opt_mtu: bool = True,
                         scale_strength: bool = True, plot_results: bool = False):
    """Applies both muscle-parameter processes to an already-scaled OpenSim
    model in one call, and PRINTS the result alongside the input model:

      opt_mtu        - instant regression-based replacement for the slow
                        LucasOptimizer: applies the fitted linear surrogate
                        from run_fitting.py
                        (Results/<model>/LinearModels/MTU_muscle_coefficients.csv)
                        to set OptimalFiberLength/TendonSlackLength.
      scale_strength - Handsfield strength scaling, applied DIRECTLY via
                        strength/scale_strength_handsfield.py (not a
                        regression). Needs height/mass since those are
                        genuine subject-specific inputs to that calculation.

    scaled_model   - path to a scaled .osim file, OR an already-loaded
                      osim.Model that was itself loaded from a file (its
                      getInputFileName() is used to find "alongside" -- pass
                      a path if you built the Model some other way).
    model_type     - 'Raja'/'Rajagopal2023', 'Catelli' or 'gait2392'.
    height, mass   - subject height (m) / mass (kg). Required only if
                      scale_strength is True.
    opt_mtu        - if True (default), sets OptimalFiberLength/TendonSlackLength.
    scale_strength - if True (default), sets MaxIsometricForce.
    plot_results   - if True (default False), also plots normalized fiber
                      length across each of hip_flexion/hip_adduction/
                      knee_angle/ankle_angle's full range of motion, input
                      vs optimized model (right leg only).

    Output filename = <input name>[_optN<N_eval>][_strengthAdj].osim,
    written next to the input file. scaled_model need not have been
    produced by this project's own scale_model_manual.py -- scale factors
    are *recovered* from scaled_model's own geometry
    (deployment/infer_scale_factors.py), so any model scaled from the same
    generic model (standard marker-based ScaleTool scaling included) works.
    MTU coefficients were fit on the right leg only; opt_mtu applies them to
    both legs, using each side's own recovered scale factors against the
    right-leg-fit coefficients (assumes bilateral symmetry of the
    muscle-parameter-vs-scale-factor relationship, not that the two sides
    are scaled identically).
    """
    if scale_strength and (height is None or mass is None):
        raise ValueError(
            "height and mass are required when scale_strength is True "
            "(pass scale_strength=False if not needed).")

    if model_type in ("Raja", "Rajagopal2023"):
        cfg = config_rajagopal2023()
    elif model_type == "Catelli":
        cfg = config_catelli()
    elif model_type == "gait2392":
        cfg = config_gait2392()
    else:
        raise ValueError(
            f"model_type must be 'Raja'/'Rajagopal2023', 'Catelli' or 'gait2392', got '{model_type}'.")

    if isinstance(scaled_model, (str, os.PathLike)):
        input_path = str(scaled_model)
        model = osim.Model(input_path)
    else:
        model = scaled_model
        input_path = model.getInputFileName()
        if not input_path:
            raise ValueError(
                "Cannot determine where to print the output: the given Model "
                "was not loaded from a file. Pass a file path instead.")
    model.initSystem()

    suffix = ""
    if opt_mtu:
        suffix += f"_optN{cfg.N_eval}"
    if scale_strength:
        suffix += "_strengthAdj"
    if not suffix:
        print("optimised_model_mtu: opt_mtu and scale_strength are both False -- "
              "nothing to do, no file written.")
        return None

    # Loaded fresh (not a clone) so it's unambiguously the untouched input,
    # used as the "before" reference for both the change report and the plots.
    original_model = osim.Model(input_path)
    original_model.initSystem()

    ref_model = osim.Model(cfg.reference_model_path)
    ref_model.initSystem()

    muscle_names_right = get_leg_muscle_names(cfg, ref_model)
    muscle_names_left = [
        n.replace(cfg.contralateral_suffix.right, cfg.contralateral_suffix.left)
        for n in muscle_names_right
    ]

    if opt_mtu:
        scale_factors = infer_scale_factors(model, ref_model, cfg)
        mtu_file = os.path.join(cfg.output_dir, "LinearModels", "MTU_muscle_coefficients.csv")
        mtu_table = _read_coeff_table(mtu_file)
        _apply_per_leg_regression(model, mtu_table, muscle_names_right, cfg, scale_factors)

    # Strength scaling needs no fitted surrogate, so it covers every muscle the Handsfield table
    # has a row for -- including ones cfg.exclude_muscles keeps out of the optimiser.
    strength_muscle_names = []
    if scale_strength:
        strength_muscle_names = muscle_names_with_handsfield_row(cfg, model)
        scale_strength_handsfield(cfg, model, height, mass, strength_muscle_names)

    folder, filename = os.path.split(input_path)
    base_name, ext = os.path.splitext(filename)
    output_path = os.path.join(folder, f"{base_name}{suffix}{ext}")
    model.printToXML(output_path)
    print(f"Wrote {output_path}")

    diag_dir = os.path.join(folder, f"{base_name}{suffix}_diagnostics")
    os.makedirs(diag_dir, exist_ok=True)

    # Each property is reported for the muscles that step touched.
    muscles_by_prop = {}
    if opt_mtu:
        muscles_by_prop["Fopt"] = muscles_by_prop["Tsl"] = muscle_names_right + muscle_names_left
    if scale_strength:
        muscles_by_prop["MaxIso"] = strength_muscle_names
    _write_change_report(diag_dir, muscles_by_prop, original_model, model)

    if plot_results:
        _plot_rom_fiber_lengths(diag_dir, model, original_model, muscle_names_right, cfg)

    return output_path


# ======================================================================
# Regression application
# ======================================================================

def _read_coeff_table(file_path: str) -> pd.DataFrame:
    if not os.path.isfile(file_path):
        raise FileNotFoundError(
            f"Fitted coefficient file not found: {file_path} -- run "
            f"run_training_pipeline.py then run_fitting.py first.")
    return pd.read_csv(file_path, index_col=0)


def _apply_per_leg_regression(model, coef_table: pd.DataFrame, muscle_names_right: list[str], cfg, scale_factors: dict):
    muscles = model.getMuscles()
    right_suffix = cfg.contralateral_suffix.right
    left_suffix = cfg.contralateral_suffix.left

    for right_name in muscle_names_right:
        left_name = right_name.replace(right_suffix, left_suffix)

        for suffix in ("Fopt", "Tsl"):
            row_name = f"{right_name}_{suffix}"
            if row_name not in coef_table.index:
                continue
            row = coef_table.loc[row_name]

            pred_right = _eval_row(row, scale_factors, cfg, right_suffix)
            pred_left = _eval_row(row, scale_factors, cfg, left_suffix)

            _set_muscle_property(muscles, right_name, suffix, pred_right)
            _set_muscle_property(muscles, left_name, suffix, pred_left)


def _eval_row(row: pd.Series, scale_factors: dict, cfg, side_suffix: str) -> float:
    """Squared-term columns (fitting/fit_linear_surrogates.py's IsQuadratic
    model selection) are always summed in unconditionally -- they're exactly
    zero for every predictor that wasn't part of the chosen model, so adding
    them is a no-op in those cases rather than something that needs
    branching on IsQuadratic here."""
    val = float(row["Intercept"])
    for col_name in cfg.scale_column_order:
        if col_name.startswith("pelvis"):
            sf_field_name = col_name  # pelvis is unpaired, shared by both legs
        else:
            sf_field_name = col_name[: -len(cfg.contralateral_suffix.right)] + side_suffix
        sf = scale_factors[sf_field_name]
        val += float(row[col_name]) * sf
        sq_col_name = col_name + "_sq"
        if sq_col_name in row.index:
            val += float(row[sq_col_name]) * sf ** 2
    return val


def _set_muscle_property(muscles, muscle_name: str, suffix: str, value: float):
    mus = muscles.get(muscle_name)
    if suffix == "Fopt":
        mus.setOptimalFiberLength(float(value))
    elif suffix == "Tsl":
        mus.setTendonSlackLength(float(value))


def _get_muscle_property(model, muscle_name: str, prop_name: str) -> float:
    mus = model.getMuscles().get(muscle_name)
    if prop_name == "Fopt":
        return mus.getOptimalFiberLength()
    if prop_name == "Tsl":
        return mus.getTendonSlackLength()
    if prop_name == "MaxIso":
        return mus.getMaxIsometricForce()
    raise ValueError(prop_name)


# ======================================================================
# Reporting
# ======================================================================

def _write_change_report(diag_dir: str, muscles_by_prop: dict[str, list[str]],
                          original_model, new_model):
    """muscles_by_prop: property -> the muscles it is reported for."""
    report_path = os.path.join(diag_dir, "changeReport.txt")
    lines = [f"optimised_model_mtu change report -- {datetime.datetime.now():%d-%b-%Y %H:%M:%S}",
             f"{'Muscle':<20} {'Prop':<8} {'Change':>10} {'Original':>14} {'Optimised':>14}"]

    muscle_names = list(dict.fromkeys(n for names in muscles_by_prop.values() for n in names))
    for muscle_name in muscle_names:
        for prop_name, prop_muscles in muscles_by_prop.items():
            if muscle_name not in prop_muscles:
                continue
            orig_val = _get_muscle_property(original_model, muscle_name, prop_name)
            new_val = _get_muscle_property(new_model, muscle_name, prop_name)

            if abs(orig_val) > 1e-12:
                pct_str = f"{100 * (new_val - orig_val) / orig_val:+.1f}%"
            else:
                pct_str = "N/A (orig=0)"

            lines.append(f"{muscle_name:<20} {prop_name:<8} {pct_str:>10} {orig_val:>14.6g} {new_val:>14.6g}")

    report_text = "\n".join(lines) + "\n"
    print(report_text, end="")
    with open(report_path, "w") as f:
        f.write(report_text)
    print(f"Wrote {report_path}")


# ======================================================================
# Plotting (plot_results=True): for each of hip_flexion_r, hip_adduction_r,
# knee_angle_r, ankle_angle_r in turn, every OTHER of those four coordinates
# is reset to 0, then that one coordinate alone is swept across its full
# range of motion. At each point, normalized fiber length is recorded
# (activation=1, equilibrateMuscles) for every RIGHT-LEG muscle that spans
# that coordinate, for both the input model and the optimized model.
# ======================================================================

def _map_coordinates_to_muscles(model, muscle_names_right: list[str], cfg, coord_names: list[str]) -> dict[str, list[str]]:
    """Reuses optimizer/group_muscles_by_joints.py's exact joint/DOF
    resolution (locked/constrained-coordinate handling included) so
    "relevant muscle for coordinate C" means the same thing here as it does
    for the training grid."""
    groups = group_muscles_by_joints(model, muscle_names_right, cfg)
    coord_set = model.getCoordinateSet()

    coord_to_muscles: dict[str, list[str]] = {c: [] for c in coord_names}
    for group in groups:
        for idx in group.dof_index:
            c_name = coord_set.get(idx).getName()
            if c_name in coord_to_muscles:
                merged = sorted(set(coord_to_muscles[c_name]) | set(group.muscle_names))
                coord_to_muscles[c_name] = merged
    return coord_to_muscles


def _get_coord_range_rad(model, coord_name: str, cfg) -> tuple[float, float]:
    if cfg.coordinate_range_overrides_deg and coord_name in cfg.coordinate_range_overrides_deg:
        lo_deg, hi_deg = cfg.coordinate_range_overrides_deg[coord_name]
        return math.radians(lo_deg), math.radians(hi_deg)
    coord = model.getCoordinateSet().get(coord_name)
    return coord.getRangeMin(), coord.getRangeMax()


def _sample_norm_fiber_length_sweep(model, state, all_coord_names: list[str], active_coord_name: str,
                                     angles_rad: np.ndarray, muscle_names: list[str]) -> np.ndarray:
    """All four candidate coordinates reset to 0 first ("mobilised
    separately"), then only active_coord_name is swept across angles_rad."""
    coord_set = model.getCoordinateSet()
    for c in all_coord_names:
        coord_set.get(c).setValue(state, 0.0)
    active_coord = coord_set.get(active_coord_name)

    muscles = model.getMuscles()
    muscle_objs = [muscles.get(m) for m in muscle_names]

    norm_fl = np.zeros((len(angles_rad), len(muscle_names)))
    for pt, angle in enumerate(angles_rad):
        active_coord.setValue(state, float(angle))
        for mus in muscle_objs:
            mus.setActivation(state, 1.0)
        model.equilibrateMuscles(state)
        for m, mus in enumerate(muscle_objs):
            norm_fl[pt, m] = mus.getNormalizedFiberLength(state)
    return norm_fl


def _save_rom_figure(coord_name: str, angles_deg: np.ndarray, muscle_names: list[str],
                      norm_fl_orig: np.ndarray, norm_fl_opt: np.ndarray, out_path: str):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    n_mus = len(muscle_names)
    n_cols = max(1, math.ceil(math.sqrt(n_mus)))
    n_rows = max(1, math.ceil(n_mus / n_cols))

    fig, axes = plt.subplots(n_rows, n_cols, figsize=(max(3, 2.8 * n_cols), max(2.5, 2.2 * n_rows)), squeeze=False)
    fig.suptitle(f"Normalized fiber length vs {coord_name}")

    for m, muscle_name in enumerate(muscle_names):
        ax = axes[m // n_cols][m % n_cols]
        ax.plot(angles_deg, norm_fl_orig[:, m], "k-", linewidth=1.2, label="Input model")
        ax.plot(angles_deg, norm_fl_opt[:, m], "r-", linewidth=1.2, label="Optimised model")
        ax.set_title(muscle_name)
        ax.set_xlabel(f"{coord_name} (deg)")
        ax.set_ylabel("norm fiber length")
        if m == 0:
            ax.legend(loc="best")

    for m in range(n_mus, n_rows * n_cols):
        axes[m // n_cols][m % n_cols].axis("off")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"Wrote {out_path}")


def _plot_rom_fiber_lengths(diag_dir: str, opt_model, orig_model, muscle_names_right: list[str], cfg):
    n_rom_points = 30
    base_coord_names = ["hip_flexion", "hip_adduction", "knee_angle", "ankle_angle"]
    coord_names = [c + cfg.contralateral_suffix.right for c in base_coord_names]

    coord_set = opt_model.getCoordinateSet()
    existing = [coord_set.getIndex(c) >= 0 for c in coord_names]
    if not all(existing):
        missing = [c for c, e in zip(coord_names, existing) if not e]
        print(f"Warning: coordinate(s) not found in model, skipping: {', '.join(missing)}")
        coord_names = [c for c, e in zip(coord_names, existing) if e]
    if not coord_names:
        return

    coord_to_muscles = _map_coordinates_to_muscles(opt_model, muscle_names_right, cfg, coord_names)

    opt_state = opt_model.initSystem()
    orig_state = orig_model.initSystem()

    for coord_name in coord_names:
        relevant_muscles = coord_to_muscles[coord_name]
        if not relevant_muscles:
            continue

        lo, hi = _get_coord_range_rad(opt_model, coord_name, cfg)
        angles_rad = np.linspace(lo, hi, n_rom_points)

        norm_fl_opt = _sample_norm_fiber_length_sweep(
            opt_model, opt_state, coord_names, coord_name, angles_rad, relevant_muscles)
        norm_fl_orig = _sample_norm_fiber_length_sweep(
            orig_model, orig_state, coord_names, coord_name, angles_rad, relevant_muscles)

        out_path = os.path.join(diag_dir, f"ROM_{coord_name}.png")
        _save_rom_figure(coord_name, np.degrees(angles_rad), relevant_muscles, norm_fl_orig, norm_fl_opt, out_path)
