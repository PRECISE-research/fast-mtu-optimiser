"""Port of matlab/scaling/scaleModelManual.m."""
from __future__ import annotations

import os

import opensim as osim


def scale_model_manual(cfg, sample_row, out_path: str | None = None) -> "osim.Model":
    """Applies manual (non-marker-based) anisotropic/isotropic body scaling
    to cfg.reference_model_path per cfg.scale_groups, using values in
    sample_row (a mapping -- dict or pandas Series -- containing every
    cfg.scale_column_order column, e.g. one row of generate_lhs_samples'
    output). Returns the scaled osim.Model (already initSystem()'d) and, if
    out_path is given, writes it to disk.

    Uses the OpenSim Python API (ScaleTool/ModelScaler/Scale) directly
    rather than writing an XML setup file and shelling out to
    opensim-cmd.exe. preserve_mass_distribution is kept True: this pipeline
    only cares about geometric scaling here -- muscle strength is applied
    separately (strength/scale_strength_handsfield.py).

    IMPORTANT: exactly one Scale object is built per unique body, with all
    of that body's cfg.scale_groups contributions merged into one Vec3
    first. ModelScaler.processModel does NOT combine multiple separate
    Scale objects that target the same segment name; it silently keeps only
    the last one added and drops the rest. The pelvis is split across three
    scale_groups (pelvis_X/Y/Z, one axis each) -- building one Scale object
    per (scale_group, body) pair instead would silently leave
    pelvis_X/pelvis_Y stuck at 1.0 (see matlab/scaling/scaleModelManual.m's
    header comment, where this was found and fixed by direct measurement).
    """
    model = osim.Model(cfg.reference_model_path)
    model.initSystem()

    # Keep scale_tool bound to a variable (not just ScaleTool().getModelScaler()
    # inline) -- getModelScaler() returns a reference into the ScaleTool's own
    # internals, and if the ScaleTool has no surviving Python reference, SWIG's
    # ownership handling can free it (and the memory model_scaler points into)
    # as soon as this statement finishes, causing a native crash (no Python
    # traceback, just an OS-level exit) the next time model_scaler is touched.
    scale_tool = osim.ScaleTool()
    model_scaler = scale_tool.getModelScaler()
    model_scaler.setApply(True)
    model_scaler.setPreserveMassDist(True)
    order = osim.ArrayStr()
    order.append("manualScale")
    model_scaler.setScalingOrder(order)

    body_scale_vec: dict[str, list[float]] = {}
    for grp in cfg.scale_groups:
        val = float(sample_row[grp.name])
        for body_name in grp.bodies:
            v = body_scale_vec.get(body_name, [1.0, 1.0, 1.0])
            if grp.axis == "X":
                v[0] = val
            elif grp.axis == "Y":
                v[1] = val
            elif grp.axis == "Z":
                v[2] = val
            else:  # 'XYZ' isotropic -- this body has only this one contributing group
                v = [val, val, val]
            body_scale_vec[body_name] = v

    scale_set = model_scaler.getScaleSet()
    for body_name, v in body_scale_vec.items():
        sc = osim.Scale()
        sc.setSegmentName(body_name)
        sc.setScaleFactors(osim.Vec3(v[0], v[1], v[2]))
        sc.setApply(True)
        scale_set.cloneAndAppend(sc)

    ok = model_scaler.processModel(model, "", -1)
    if not ok:
        sample_id = sample_row["SampleID"] if "SampleID" in sample_row else "?"
        raise RuntimeError(f"ModelScaler.processModel returned false for sample {sample_id}.")

    if out_path:
        out_dir = os.path.dirname(out_path)
        if out_dir and not os.path.isdir(out_dir):
            os.makedirs(out_dir, exist_ok=True)
        model.printToXML(out_path)

    return model
