"""Port of matlab/optimizer/sampleGroupedMuscleQuantities.m."""
from __future__ import annotations

import numpy as np


def sample_grouped_muscle_quantities(osim_model, current_state, group, n_eval: int, mode: str) -> dict[str, np.ndarray]:
    """One grid pass shared by every muscle in `group`.

    mode = 'all': for each grid point, sets activation=1 for every muscle in
      the group, calls osim_model.equilibrateMuscles(current_state) ONCE
      (this equilibrates every muscle in the whole model regardless, so
      doing it once per group instead of once per muscle is a pure win),
      then reads [MTL, LfibNorm, Lten, ActiveFiberForce, PennationAngle] per
      muscle -- same 5 columns as the original MATLAB 'all' case.
    mode = 'MTL': no equilibration needed (position-level only), reads
      GeometryPath length per muscle.

    osim_model must already have had initSystem() called; current_state is
    that same state, reused (not re-initialized per muscle).

    Grid points are enumerated via numpy meshgrid instead of MATLAB's
    ndgrid -- the *order* points are visited in differs from the MATLAB
    version, but since every point is still visited exactly once and both
    the reference-model and target-model calls for a given group use this
    same function, the resulting per-muscle regression (order-invariant) is
    unaffected.

    Returns a dict: muscle name -> [nPoints x nCols] ndarray.
    """
    n_dof = len(group.dof_index)
    dof_vals = [np.linspace(lo, hi, n_eval) for lo, hi in group.ranges]

    if n_dof == 1:
        points = dof_vals[0].reshape(-1, 1)
    else:
        mesh = np.meshgrid(*dof_vals, indexing="ij")
        points = np.stack([m.ravel() for m in mesh], axis=1)
    n_points = points.shape[0]

    # By name, never by index: the group was built on the reference model and
    # is also sampled on target models, whose CoordinateSet can be ordered
    # differently. Indexing set the wrong coordinates on any model with an
    # extra coordinate (a Theia model's knee_rot_r shifts every later one),
    # silently returning MTLs from the wrong poses.
    names = getattr(group, "dof_names", None)
    if not names:
        raise ValueError(
            "MuscleGroup has no dof_names (built before coordinates were stored by name) - "
            "rebuild it with group_muscles_by_joints / build_reference_cache")
    coord_objs = [osim_model.getCoordinateSet().get(name) for name in names]
    muscle_objs = [osim_model.getMuscles().get(name) for name in group.muscle_names]

    if mode == "all":
        n_cols = 5
    elif mode == "MTL":
        n_cols = 1
    else:
        raise ValueError(f"Unknown mode {mode}")

    results = {name: np.zeros((n_points, n_cols)) for name in group.muscle_names}

    for pt in range(n_points):
        for d, coord in enumerate(coord_objs):
            coord.setValue(current_state, float(points[pt, d]))

        if mode == "all":
            for mus in muscle_objs:
                mus.setActivation(current_state, 1.0)
            osim_model.equilibrateMuscles(current_state)
            for name, mus in zip(group.muscle_names, muscle_objs):
                results[name][pt, :] = (
                    mus.getGeometryPath().getLength(current_state),
                    mus.getNormalizedFiberLength(current_state),
                    mus.getTendonLength(current_state),
                    mus.getActiveFiberForce(current_state),
                    mus.getPennationAngle(current_state),
                )
        else:  # 'MTL'
            for name, mus in zip(group.muscle_names, muscle_objs):
                results[name][pt, 0] = mus.getGeometryPath().getLength(current_state)

    return results
