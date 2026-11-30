#!/usr/bin/env python3
"""Standalone version of the parent project's matlab/deployment/optimisedModelMTU.m:
applies a pre-fitted linear surrogate for muscle-parameter (OptimalFiberLength/
TendonSlackLength) optimization and/or Handsfield strength scaling to an
already-scaled OpenSim model.

This copy needs ONLY the Python standard library (json, csv, math, re,
xml.etree.ElementTree, argparse) -- no numpy/pandas, no OpenSim API/install.
It reads and edits the .osim file directly as XML rather than simulating with
OpenSim, so unlike the full-repo version it CANNOT produce diagnostic
ROM/fiber-length plots (that needs equilibrateMuscles from the OpenSim API) --
only the .osim output and a text change report. If you have the full repo and
OpenSim's MATLAB API installed, use matlab/deployment/optimisedModelMTU.m
instead for that extra capability; this file is for distributing to people
who only need to apply an already-fitted model and don't want the whole
pipeline or an OpenSim install.

Requires Python 3.9+ (for xml.etree.ElementTree.indent, used for readable
output formatting -- everything else works on 3.6+).

Usage as a library:
    from optimise_model_mtu import optimise_model_mtu
    optimise_model_mtu("subject01_scaled.osim", "Rajagopal2023",
                        height=1.75, mass=72, opt_mtu=True, scale_strength=True)

Usage from the command line:
    python optimise_model_mtu.py subject01_scaled.osim --model-type Rajagopal2023 \\
        --height 1.75 --mass 72

Output: <input name>[_optN<N_eval>][_strengthAdj].osim written next to the
input file, plus <output name>_diagnostics/changeReport.txt (before/after
value and % change for every muscle/property actually touched, printed to
the console too). Both legs are processed (regression coefficients were fit
on the right leg only and mirrored to the left using each side's own
recovered scale factors, exactly as in the full-repo version).

Scale factors are recovered from the input model's own joint-offset geometry
(comparing against the bundled referenceModel.osim), the same approach as
matlab/deployment/inferScaleFactors.m, just reimplemented by walking the
joint's <socket_parent_frame>/<socket_child_frame> to the matching
<PhysicalOffsetFrame>'s <translation> instead of calling
Joint.getParentFrame().findTransformInBaseFrame() -- valid because every
frame used here is directly attached to its body (verified against
RajagopalLaiUhlrich2023.osim), so translation-in-parent IS the
transform-in-base-frame; it would NOT be valid for a frame chained through
another offset frame. PhysicalOffsetFrame names are only unique WITHIN one
joint's own <frames> list (the same name, e.g. "femur_r_offset", is reused
with different offsets by more than one joint in this model) -- frame
lookups here are deliberately scoped to search only within the joint element
already found, never the whole document, to avoid picking up the wrong one.
"""

import argparse
import csv
import datetime
import json
import math
import os
import re
import xml.etree.ElementTree as ET


# ======================================================================
# Public entry point
# ======================================================================

def optimise_model_mtu(scaled_model_path, model_type, height=None, mass=None,
                        opt_mtu=True, scale_strength=True, coeff_dir=None):
    if scale_strength and (height is None or mass is None):
        raise ValueError(
            "height and mass are required when scale_strength is True "
            "(pass scale_strength=False if not needed).")

    if coeff_dir is None:
        coeff_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "coefficients")
    model_dir = os.path.join(coeff_dir, model_type)
    if not os.path.isdir(model_dir):
        raise ValueError(f"No coefficients found for model_type '{model_type}' "
                          f"(expected folder {model_dir}).")

    with open(os.path.join(model_dir, "config.json")) as f:
        cfg = json.load(f)

    suffix = ""
    if opt_mtu:
        suffix += f"_optN{cfg['N_eval']}"
    if scale_strength:
        suffix += "_strengthAdj"
    if not suffix:
        print("optimiseModelMTU: opt_mtu and scale_strength are both False -- "
              "nothing to do, no file written.")
        return

    # orig_tree: untouched, kept only as the "before" reference for the
    # change report. tree: the working copy that gets edited and written.
    orig_tree = ET.parse(scaled_model_path)
    tree = ET.parse(scaled_model_path)
    ref_tree = ET.parse(os.path.join(model_dir, cfg["referenceModelFile"]))

    scaled_jointset = _get_first(tree.getroot(), "JointSet")
    ref_jointset = _get_first(ref_tree.getroot(), "JointSet")
    scaled_forceset = _get_first(tree.getroot(), "ForceSet")
    orig_forceset = _get_first(orig_tree.getroot(), "ForceSet")

    right_suffix = cfg["contralateralSuffix"]["right"]
    left_suffix = cfg["contralateralSuffix"]["left"]

    scale_factors = {}
    for grp in cfg["scaleGroups"]:
        scale_factors[grp["name"]] = _measure_group_scale(scaled_jointset, ref_jointset, grp)
        if grp["name"].endswith(right_suffix):
            left_grp = dict(grp)
            left_grp["name"] = grp["name"][: -len(right_suffix)] + left_suffix
            left_grp["measureJoint"] = grp["measureJoint"].replace(right_suffix, left_suffix)
            scale_factors[left_grp["name"]] = _measure_group_scale(scaled_jointset, ref_jointset, left_grp)

    mtu_coeff_path = os.path.join(model_dir, cfg["mtuCoefficientsFile"])
    muscle_names_right = _right_muscle_names_from_coeff_table(mtu_coeff_path)
    muscle_names_left = [n[: -len(right_suffix)] + left_suffix for n in muscle_names_right]

    if opt_mtu:
        coeff_rows = _read_coeff_table(mtu_coeff_path)
        _apply_per_leg_regression(scaled_forceset, coeff_rows, muscle_names_right, cfg, scale_factors)

    # Strength scaling needs no fitted surrogate, so it covers every muscle the Handsfield table
    # has a row for -- including ones the MTU table leaves out (cfg's excludeMuscles).
    strength_muscle_names = []
    if scale_strength:
        strength_muscle_names = _muscle_names_with_handsfield_row(model_dir, cfg, scaled_forceset)
        _apply_strength_scaling(model_dir, cfg, scaled_forceset, height, mass, strength_muscle_names)

    folder, filename = os.path.split(scaled_model_path)
    base_name, ext = os.path.splitext(filename)
    output_path = os.path.join(folder, f"{base_name}{suffix}{ext}")
    if hasattr(ET, "indent"):
        ET.indent(tree, space="\t")
    tree.write(output_path, encoding="UTF-8", xml_declaration=True)
    print(f"Wrote {output_path}")

    diag_dir = os.path.join(folder, f"{base_name}{suffix}_diagnostics")
    os.makedirs(diag_dir, exist_ok=True)

    # Each property is reported for the muscles that step touched.
    muscles_by_prop = {}
    if opt_mtu:
        muscles_by_prop["Fopt"] = muscles_by_prop["Tsl"] = muscle_names_right + muscle_names_left
    if scale_strength:
        muscles_by_prop["MaxIso"] = strength_muscle_names
    _write_change_report(diag_dir, muscles_by_prop, orig_forceset, scaled_forceset)


# ======================================================================
# XML helpers (stdlib xml.etree.ElementTree)
# ======================================================================

def _get_first(root, tag):
    el = root.find(f".//{tag}")
    if el is None:
        raise ValueError(f"<{tag}> not found in model file.")
    return el


def _find_by_name_attr(root_elem, name):
    """Search all DESCENDANTS of root_elem (not the whole document -- callers
    rely on this scoping) for the first element whose "name" attribute equals
    name. Element.iter() includes root_elem itself; harmless here since
    root_elem's own name never equals what we search for (see call sites)."""
    for el in root_elem.iter():
        if el.get("name") == name:
            return el
    return None


def _get_scalar(elem, tag):
    child = elem.find(tag)
    if child is None or child.text is None:
        raise ValueError(f"<{tag}> not found under element \"{elem.get('name')}\".")
    return float(child.text)


def _set_scalar(elem, tag, value):
    child = elem.find(tag)
    if child is None:
        raise ValueError(f"<{tag}> not found under element \"{elem.get('name')}\".")
    child.text = f"{value:.17g}"


def _get_joint_frame_offset(jointset_elem, joint_name, frame_side):
    joint_el = _find_by_name_attr(jointset_elem, joint_name)
    if joint_el is None:
        raise ValueError(f'Joint "{joint_name}" not found in model.')
    if frame_side == "parent":
        socket_tag = "socket_parent_frame"
    elif frame_side == "child":
        socket_tag = "socket_child_frame"
    else:
        raise ValueError(f"measureFrame must be 'parent' or 'child', got {frame_side}")
    socket_el = joint_el.find(socket_tag)
    frame_name = socket_el.text.strip()
    # Scoped to joint_el's own descendants -- PhysicalOffsetFrame names
    # repeat across different joints in this model (see module docstring).
    frame_el = _find_by_name_attr(joint_el, frame_name)
    if frame_el is None:
        raise ValueError(f'Frame "{frame_name}" not found within joint "{joint_name}".')
    trans_el = frame_el.find("translation")
    return [float(x) for x in trans_el.text.split()]


def _measure_group_scale(scaled_jointset, ref_jointset, grp):
    pS = _get_joint_frame_offset(scaled_jointset, grp["measureJoint"], grp["measureFrame"])
    pR = _get_joint_frame_offset(ref_jointset, grp["measureJoint"], grp["measureFrame"])
    axis = grp["axis"]
    if axis == "X":
        return pS[0] / pR[0]
    if axis == "Y":
        return pS[1] / pR[1]
    if axis == "Z":
        return pS[2] / pR[2]
    normS = math.sqrt(sum(v * v for v in pS))
    normR = math.sqrt(sum(v * v for v in pR))
    return normS / normR


# ======================================================================
# Regression application (mirrors matlab/deployment/optimisedModelMTU.m)
# ======================================================================

def _read_coeff_table(coeff_file):
    with open(coeff_file, newline="") as f:
        reader = csv.DictReader(f)
        rows = {}
        for r in reader:
            row_name = r["Row"]
            values = {}
            for k, v in r.items():
                if k == "Row":
                    continue
                if k == "IsQuadratic":
                    values[k] = v
                else:
                    values[k] = float(v)
            rows[row_name] = values
    return rows


def _right_muscle_names_from_coeff_table(coeff_file):
    with open(coeff_file, newline="") as f:
        reader = csv.DictReader(f)
        row_names = [r["Row"] for r in reader]
    seen = []
    for name in row_names:
        base = re.sub(r"_(Fopt|Tsl)$", "", name)
        if base not in seen:
            seen.append(base)
    return seen


def _apply_per_leg_regression(forceset, coeff_rows, muscle_names_right, cfg, scale_factors):
    right_suffix = cfg["contralateralSuffix"]["right"]
    left_suffix = cfg["contralateralSuffix"]["left"]

    for right_name in muscle_names_right:
        left_name = right_name[: -len(right_suffix)] + left_suffix

        for prop in ("Fopt", "Tsl"):
            row_name = f"{right_name}_{prop}"
            if row_name not in coeff_rows:
                continue
            row = coeff_rows[row_name]

            pred_right = _eval_regression_row(row, scale_factors, cfg, right_suffix)
            pred_left = _eval_regression_row(row, scale_factors, cfg, left_suffix)

            _set_muscle_property(forceset, right_name, prop, pred_right)
            _set_muscle_property(forceset, left_name, prop, pred_left)


def _eval_regression_row(row, scale_factors, cfg, side_suffix):
    right_suffix = cfg["contralateralSuffix"]["right"]
    val = row["Intercept"]
    for col in cfg["scaleColumnOrder"]:
        if col.startswith("pelvis"):
            sf_field = col  # pelvis is unpaired, shared by both legs
        else:
            sf_field = col[: -len(right_suffix)] + side_suffix
        sf = scale_factors[sf_field]
        val += row[col] * sf
        sq_col = col + "_sq"
        if sq_col in row:
            val += row[sq_col] * sf ** 2
    return val


def _set_muscle_property(forceset, muscle_name, prop, value):
    mus = _find_by_name_attr(forceset, muscle_name)
    if mus is None:
        raise ValueError(f'Muscle "{muscle_name}" not found in model.')
    tag = {"Fopt": "optimal_fiber_length", "Tsl": "tendon_slack_length", "MaxIso": "max_isometric_force"}[prop]
    _set_scalar(mus, tag, value)


def _get_muscle_property(forceset, muscle_name, prop):
    mus = _find_by_name_attr(forceset, muscle_name)
    if mus is None:
        raise ValueError(f'Muscle "{muscle_name}" not found in model.')
    tag = {"Fopt": "optimal_fiber_length", "Tsl": "tendon_slack_length", "MaxIso": "max_isometric_force"}[prop]
    return _get_scalar(mus, tag)


# ======================================================================
# Handsfield strength scaling (mirrors matlab/strength/scaleStrengthHandsfield.m
# and recalculateMuscleVolumes_EM.m; ported to work on the XML tree instead of
# a live Model, and to take an explicit muscle_names list like the full-repo
# version does)
# ======================================================================

def _muscle_names_with_handsfield_row(model_dir, cfg, forceset):
    """Every muscle in the model that the Handsfield coefficient table has a row for, in model
    order. A muscle with no row (a torso muscle, say) keeps its force."""
    hf_path = os.path.join(model_dir, cfg["handsfieldCoeffFile"])
    with open(hf_path, newline="") as f:
        hf_names = {r["MuscleNames"].strip().strip("'\"") for r in csv.DictReader(f)}
    names = []
    for el in forceset.iter():
        name = el.get("name")
        if name in hf_names and name not in names and el.find("max_isometric_force") is not None:
            names.append(name)
    return names


def _apply_strength_scaling(model_dir, cfg, forceset, height, mass, muscle_names):
    hf_path = os.path.join(model_dir, cfg["handsfieldCoeffFile"])
    with open(hf_path, newline="") as f:
        reader = csv.DictReader(f)
        hf_rows = list(reader)
    hf_by_name = {r["MuscleNames"].strip().strip("'\""): r for r in hf_rows}

    muscle_info = []
    for name in muscle_names:
        opt_fiber_length_m = _get_muscle_property(forceset, name, "Fopt")
        force = _get_muscle_property(forceset, name, "MaxIso")
        opt_fiber_length_cm = opt_fiber_length_m * 100  # m -> cm, Handsfield convention
        specific_tension = 55.0  # N/cm^2, O'Brien et al. 2010
        present_volume = (force * opt_fiber_length_cm) / specific_tension

        if name not in hf_by_name:
            raise ValueError(f'No Handsfield coefficient row found for muscle "{name}".')
        row = hf_by_name[name]

        muscle_info.append({
            "muscleNames": name,
            "muscleOptFiberLength": opt_fiber_length_cm,
            "specificTension": specific_tension,
            "muscleForce": force,
            "presentVolume": present_volume,
            "b1": float(row["b1"]),
            "b2": float(row["b2"]),
        })

    total_volume = (47 * mass * height) + 1285  # Handsfield 2014, fig 5A; single lower limb
    muscle_info = _recalculate_muscle_volumes_portable(muscle_info, total_volume)

    for info in muscle_info:
        updated_force = (info["specificTension"] * info["updatedVolume"]) / info["muscleOptFiberLength"]
        _set_muscle_property(forceset, info["muscleNames"], "MaxIso", updated_force)


def _recalculate_muscle_volumes_portable(m_info, tV):
    """Verbatim port of recalculateMuscleVolumes_EM.m's multi-segment volume
    redistribution -- do not "simplify" this; the exact string-matching
    quirks (e.g. the gemelli/obt_internus special case) are load-bearing for
    muscles whose Handsfield-fitted names don't line up cleanly with the
    model's own per-segment naming."""
    mnames = [m["muscleNames"] for m in m_info]

    def is_multiseg(name):
        return any(ch.isdigit() for ch in name) or any(
            tag in name for tag in ("addmag", "edl", "ehl", "per", "gemelli"))

    def contains_side(names, substr, side_char):
        return [j for j, n in enumerate(names) if substr in n and n[-1] == side_char]

    for ii, info in enumerate(m_info):
        if info["b1"] != 0 and info["b2"] != 0:
            info["updatedVolume"] = (info["b1"] * tV) + info["b2"]
            if is_multiseg(mnames[ii]):
                mcheck = re.sub(r"\d+", "", mnames[ii])
                side_char = mcheck[-1]
                iseg = contains_side(mnames, mcheck[:-2], side_char)

                if len(iseg) == 1:
                    if "addmag" in mcheck:
                        iseg = contains_side(mnames, "addmag", side_char)
                    elif "edl" in mcheck or "ehl" in mcheck:
                        iseg = [j for j, n in enumerate(mnames)
                                if ("edl" in n or "ehl" in n) and n[-1] == side_char]
                    elif "per" in mcheck:
                        iseg = contains_side(mnames, "per", side_char)
                    elif "gemelli" in mcheck:
                        iseg = contains_side(mnames, "gemelli", side_char)

                tot_present_vol = sum(m_info[k]["presentVolume"] for k in iseg)

                if "gemelli" in mcheck:
                    info["updatedVolume"] = info["updatedVolume"] * (1 / 3)
                elif "obt_internus" in mcheck:
                    iseg = contains_side(mnames, "gemelli", side_char)
                    volume_gemelli = (m_info[iseg[0]]["b1"] * tV) + m_info[iseg[0]]["b2"]
                    info["updatedVolume"] = (info["updatedVolume"] + volume_gemelli / 3) * (1 / 3)
                else:
                    info["updatedVolume"] = info["updatedVolume"] * info["presentVolume"] / tot_present_vol
        else:
            info["updatedVolume"] = info["presentVolume"]

    return m_info


# ======================================================================
# Reporting
# ======================================================================

def _write_change_report(diag_dir, muscles_by_prop, orig_forceset, new_forceset):
    """muscles_by_prop: property -> the muscles it is reported for."""
    report_path = os.path.join(diag_dir, "changeReport.txt")
    lines = [f"optimiseModelMTU change report -- {datetime.datetime.now():%d-%b-%Y %H:%M:%S}",
             f"{'Muscle':<20} {'Prop':<8} {'Change':>10} {'Original':>14} {'Optimised':>14}"]

    muscle_names = list(dict.fromkeys(n for names in muscles_by_prop.values() for n in names))
    for muscle_name in muscle_names:
        for prop, prop_muscles in muscles_by_prop.items():
            if muscle_name not in prop_muscles:
                continue
            orig_val = _get_muscle_property(orig_forceset, muscle_name, prop)
            new_val = _get_muscle_property(new_forceset, muscle_name, prop)

            if abs(orig_val) > 1e-12:
                pct_str = f"{100 * (new_val - orig_val) / orig_val:+.1f}%"
            else:
                pct_str = "N/A (orig=0)"

            lines.append(f"{muscle_name:<20} {prop:<8} {pct_str:>10} {orig_val:>14.6g} {new_val:>14.6g}")

    report_text = "\n".join(lines) + "\n"
    print(report_text, end="")
    with open(report_path, "w") as f:
        f.write(report_text)
    print(f"Wrote {report_path}")


# ======================================================================
# CLI
# ======================================================================

def _main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scaled_model_path", help="Path to the scaled .osim file to optimise.")
    parser.add_argument("--model-type", required=True, help="e.g. Rajagopal2023 (selects coefficients/<model-type>/).")
    parser.add_argument("--height", type=float, default=None, help="Subject height in metres (required if --scale-strength).")
    parser.add_argument("--mass", type=float, default=None, help="Subject mass in kg (required if --scale-strength).")
    parser.add_argument("--no-opt-mtu", dest="opt_mtu", action="store_false", help="Skip OptimalFiberLength/TendonSlackLength optimisation.")
    parser.add_argument("--no-scale-strength", dest="scale_strength", action="store_false", help="Skip Handsfield strength scaling.")
    parser.add_argument("--coeff-dir", default=None, help="Override the coefficients folder (default: ../coefficients next to this script).")
    parser.set_defaults(opt_mtu=True, scale_strength=True)
    args = parser.parse_args()

    optimise_model_mtu(args.scaled_model_path, args.model_type, height=args.height, mass=args.mass,
                        opt_mtu=args.opt_mtu, scale_strength=args.scale_strength, coeff_dir=args.coeff_dir)


if __name__ == "__main__":
    _main()
