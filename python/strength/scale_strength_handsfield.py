"""Port of matlab/strength/scaleStrengthHandsfield.m."""
from __future__ import annotations

import pandas as pd

from strength.recalculate_muscle_volumes import recalculate_muscle_volumes


def _clean_coeff_names(series: pd.Series) -> pd.Series:
    return (series.astype(str).str.strip()
            .str.replace("'", "", regex=False)
            .str.replace('"', "", regex=False))


def _read_coeff_table(cfg) -> pd.DataFrame:
    if cfg.handsfield_coeff_file.lower().endswith(".xlsx"):
        return pd.read_excel(cfg.handsfield_coeff_file)
    return pd.read_csv(cfg.handsfield_coeff_file)


def muscle_names_with_handsfield_row(cfg, model) -> list[str]:
    """Port of matlab/strength/muscleNamesWithHandsfieldRow.m.

    Every muscle in model that the Handsfield coefficient table has a row
    for, in model order. This is what deployment strength-scales: the step
    needs no fitted surrogate, so a muscle in cfg.exclude_muscles is still
    covered. A muscle with no row (a torso muscle, say) keeps its force.
    """
    coeff_names = set(_clean_coeff_names(_read_coeff_table(cfg)["MuscleNames"]))
    muscles = model.getMuscles()
    names = [muscles.get(i).getName() for i in range(muscles.getSize())]
    return [name for name in names if name in coeff_names]


def scale_strength_handsfield(cfg, model, height: float, mass: float, muscle_names: list[str]):
    """Handsfield et al. (2014) muscle-volume-based strength scaling.

    model must already be loaded + initSystem()'d (typically the model just
    returned by optim_muscle_params_cached, so strength is scaled using the
    *optimized* OptimalFiberLength, per this project's
    scale -> optimize -> strength-scale ordering). Mutates model's
    MaxIsometricForce in place for every muscle in muscle_names and returns
    it, plus the per-muscle muscle_info list (volumes/forces) for
    inspection/logging.

    Muscle names are matched by exact string equality after
    trimming/stripping stray quote characters (gait2392's Handsfield xlsx
    has names like "''glut_med1_r''").
    """
    coeff_table = _read_coeff_table(cfg)
    coeff_names = _clean_coeff_names(coeff_table["MuscleNames"]).to_numpy()
    b1_all = coeff_table["b1"].to_numpy()
    b2_all = coeff_table["b2"].to_numpy()

    muscles = model.getMuscles()

    muscle_info: list[dict] = []
    for name in muscle_names:
        mus = muscles.get(name)
        info: dict = {"muscleNames": name}
        info["muscleOptFiberLength"] = mus.getOptimalFiberLength() * 100  # m -> cm, Handsfield convention
        info["specificTension"] = 55.0  # N/cm^2, O'Brien et al. 2010
        info["muscleForce"] = mus.getMaxIsometricForce()
        info["presentVolume"] = (info["muscleForce"] * info["muscleOptFiberLength"]) / info["specificTension"]

        match_idx = next((i for i, n in enumerate(coeff_names) if n == name), None)
        if match_idx is None:
            raise ValueError(
                f'No Handsfield coefficient row found for muscle "{name}" in '
                f'{cfg.handsfield_coeff_file}')
        info["b1"] = float(b1_all[match_idx])
        info["b2"] = float(b2_all[match_idx])

        muscle_info.append(info)

    total_volume = (47 * mass * height) + 1285  # Handsfield 2014, fig 5A; single lower limb
    muscle_info = recalculate_muscle_volumes(muscle_info, total_volume)

    for info in muscle_info:
        updated_force = (info["specificTension"] * info["updatedVolume"]) / info["muscleOptFiberLength"]
        info["updatedMuscleForce"] = updated_force
        muscles.get(info["muscleNames"]).setMaxIsometricForce(updated_force)

    return model, muscle_info
