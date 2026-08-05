"""Port of matlab/deployment/buildMinimalDeploymentPackage.m.

(Re)builds minimalDeployment/coefficients/<cfg.model_name>/ from a fitted
model's config + its fitted coefficients, for distribution via
minimalDeployment/matlab/optimiseModelMTU.m and
minimalDeployment/python/optimise_model_mtu.py.

Run this AFTER run_training_pipeline(cfg) and run_fitting(cfg) have
produced Results/<cfg.model_name>/LinearModels/MTU_muscle_coefficients.csv.

Does NOT verify that cfg.reference_model_path uses the OpenSim 4.x
Frames-based .osim schema that minimalDeployment's XML parsing assumes --
see minimalDeployment/README.md, "Currently supported models".
"""
from __future__ import annotations

import json
import os
import shutil

import pandas as pd


def build_minimal_deployment_package(cfg, project_root: str):
    out_dir = os.path.join(project_root, "minimalDeployment", "coefficients", cfg.model_name)
    os.makedirs(out_dir, exist_ok=True)

    mtu_src = os.path.join(cfg.output_dir, "LinearModels", "MTU_muscle_coefficients.csv")
    if not os.path.isfile(mtu_src):
        raise FileNotFoundError(
            f"{mtu_src} not found -- run run_training_pipeline(cfg) then run_fitting(cfg) first.")
    shutil.copyfile(mtu_src, os.path.join(out_dir, "MTU_muscle_coefficients.csv"))
    print(f"Copied {mtu_src}")

    if cfg.handsfield_coeff_file.lower().endswith(".xlsx"):
        hf_raw = pd.read_excel(cfg.handsfield_coeff_file)
    else:
        hf_raw = pd.read_csv(cfg.handsfield_coeff_file)
    clean_names = (hf_raw["MuscleNames"].astype(str).str.strip()
                   .str.replace("'", "", regex=False).str.replace('"', "", regex=False))
    hf_out = pd.DataFrame({"MuscleNames": clean_names, "b1": hf_raw["b1"], "b2": hf_raw["b2"]})
    hf_out.to_csv(os.path.join(out_dir, "handsfieldRegressionCoefficients.csv"), index=False)
    print(f"Converted {cfg.handsfield_coeff_file} -> handsfieldRegressionCoefficients.csv ({len(hf_out)} rows)")

    shutil.copyfile(cfg.reference_model_path, os.path.join(out_dir, "referenceModel.osim"))
    print(f"Copied {cfg.reference_model_path} -> referenceModel.osim")

    scale_groups_out = [
        {"name": g.name, "axis": g.axis, "measureJoint": g.measure_joint, "measureFrame": g.measure_frame}
        for g in cfg.scale_groups
    ]

    json_cfg = {
        "modelName": cfg.model_name,
        "referenceModelFile": "referenceModel.osim",
        "mtuCoefficientsFile": "MTU_muscle_coefficients.csv",
        "handsfieldCoeffFile": "handsfieldRegressionCoefficients.csv",
        "contralateralSuffix": {"right": cfg.contralateral_suffix.right, "left": cfg.contralateral_suffix.left},
        "scaleGroups": scale_groups_out,
        "scaleColumnOrder": cfg.scale_column_order,
        "N_eval": cfg.N_eval,
    }

    with open(os.path.join(out_dir, "config.json"), "w") as f:
        json.dump(json_cfg, f, indent=4)
    print("Wrote config.json")

    print(f'\nminimalDeployment package for "{cfg.model_name}" ready at {out_dir}')
