"""Port of matlab/runTrainingPipeline.m -- config-driven orchestrator:
generate LHS samples, then for each one -- scale -> optimize (cached) ->
extract -- in parallel via a process pool, writing one small CSV row per
sample plus a sampleLog.csv (always kept, so any sample can be regenerated
deterministically later). Only cfg changes per model (see
config/config_rajagopal2023.py and config_gait2392.py); this file doesn't
reference Rajagopal- or gait2392-specific names anywhere.

  mode = 'resume' (default) -- only generates SampleIDs whose
    discreteVariables/sample_<id>.csv doesn't already exist or is stale
    (see determine_samples_to_process.py).
  mode = 'recreate' -- ignores whatever's on disk and (re)generates every
    sample, overwriting existing files.

Fitting (run_fitting.py) is a separate, later step -- kept decoupled so a
partially-completed or interrupted run's data can still be loaded and fit
without rerunning the (expensive) sampling.

PARALLELIZATION: uses concurrent.futures.ProcessPoolExecutor as the
analogue of MATLAB's parfor -- each worker is a separate OS process that
imports opensim independently and loads its own fresh Model objects per
sample (mirroring the MATLAB version's per-worker memory-scaling caveats:
peak memory scales roughly with worker count). cfg.max_workers caps the
pool size (None uses ProcessPoolExecutor's own default, os.cpu_count()).
build_reference_cache's result is picklable (plain dataclasses/ndarrays,
no live OpenSim handles) and is sent once to each worker as a submit()
argument, playing the same role as MATLAB's parfor broadcast variable.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import opensim as osim
import pandas as pd

from config.leg_muscles import get_leg_muscle_names
from determine_samples_to_process import determine_samples_to_process
from extraction.extract_muscle_params import extract_muscle_params
from optimizer.build_reference_cache import build_reference_cache
from optimizer.optim_muscle_params_cached import optim_muscle_params_cached
from scaling.lhs_samples import generate_lhs_samples
from scaling.scale_model_manual import scale_model_manual


def _process_one_sample(cfg, ref_cache, sample_row_dict, muscle_names, discrete_var_dir, models_dir):
    """Runs in a worker process -- must be a module-level function (not a
    closure) so it's picklable for ProcessPoolExecutor."""
    sample_id = int(sample_row_dict["SampleID"])
    t_start = time.time()
    try:
        tmp_model_path = os.path.join(
            tempfile.gettempdir(), f"{cfg.model_name}_scaled_{sample_id}.osim")
        scale_model_manual(cfg, sample_row_dict, tmp_model_path)

        opt_model, _ = optim_muscle_params_cached(ref_cache, tmp_model_path)

        row = extract_muscle_params(ref_cache, opt_model, muscle_names)
        full_row = {**sample_row_dict, **row}
        pd.DataFrame([full_row]).to_csv(
            os.path.join(discrete_var_dir, f"sample_{sample_id}.csv"), index=False)

        if cfg.keep_intermediate_models:
            import shutil
            shutil.copyfile(tmp_model_path,
                             os.path.join(models_dir, f"{cfg.model_name}_scaled_{sample_id}.osim"))
            opt_model.printToXML(os.path.join(models_dir, f"{cfg.model_name}_opt_{sample_id}.osim"))

        if os.path.isfile(tmp_model_path):
            os.remove(tmp_model_path)

        return sample_id, True, None, time.time() - t_start
    except Exception as exc:  # noqa: BLE001 -- mirrors MATLAB's catch ME
        return sample_id, False, f"{exc}\n{traceback.format_exc()}", time.time() - t_start


def run_training_pipeline(cfg, mode: str = "resume"):
    os.makedirs(cfg.output_dir, exist_ok=True)
    discrete_var_dir = os.path.join(cfg.output_dir, "discreteVariables")
    os.makedirs(discrete_var_dir, exist_ok=True)
    models_dir = os.path.join(cfg.output_dir, "models")
    if cfg.keep_intermediate_models:
        os.makedirs(models_dir, exist_ok=True)

    T = generate_lhs_samples(cfg)
    T.to_csv(os.path.join(cfg.output_dir, "sampleLog.csv"), index=False)
    print(f"Wrote sampleLog.csv ({len(T)} samples, seed={cfg.rng_seed}).")

    sample_ids_to_process, resumed_count, stale_count = determine_samples_to_process(cfg, T, mode)
    n_samples = len(T)
    print(f"Mode: {mode}. {resumed_count}/{n_samples} samples already done and kept, "
          f"{stale_count} flagged stale/mismatched, {len(sample_ids_to_process)} to generate now.")

    if not sample_ids_to_process:
        print("Nothing to do -- every sample already exists and matches the current config.")
        return

    print("Building reference cache (one-time cost for this whole run)...")
    t0 = time.time()
    ref_cache = build_reference_cache(cfg)
    print(f"Reference cache built in {(time.time() - t0) / 60:.1f} min.")

    ref_model_for_naming = osim.Model(cfg.reference_model_path)
    ref_model_for_naming.initSystem()
    muscle_names = get_leg_muscle_names(cfg, ref_model_for_naming)

    max_workers = cfg.max_workers
    print(f"Running {len(sample_ids_to_process)} samples across "
          f"{max_workers or os.cpu_count()} workers.")

    id_to_row = {int(r["SampleID"]): r.to_dict() for _, r in T.iterrows()}

    success: dict[int, bool] = {}
    err_msgs: dict[int, str | None] = {}
    sample_times: dict[int, float] = {}

    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_process_one_sample, cfg, ref_cache, id_to_row[sid],
                        muscle_names, discrete_var_dir, models_dir): sid
            for sid in sample_ids_to_process
        }
        for future in as_completed(futures):
            sample_id, ok, err, dt = future.result()
            success[sample_id] = ok
            err_msgs[sample_id] = err
            sample_times[sample_id] = dt
            if not ok:
                print(f"Sample {sample_id} FAILED: {err}")

    n_ok = sum(success.values()) + resumed_count
    print(f"\n=== run_training_pipeline complete: {n_ok}/{n_samples} samples succeeded (overall) ===")
    if sample_times:
        print(f"Mean per-sample time this run: {sum(sample_times.values()) / len(sample_times) / 60:.1f} min")
    failed_ids = [sid for sid, ok in success.items() if not ok]
    if failed_ids:
        print(f"Failed sample IDs: {failed_ids}")
        for sid in failed_ids:
            print(f"  sample {sid}: {err_msgs[sid]}")


if __name__ == "__main__":
    from config.config_rajagopal2023 import config_rajagopal2023

    run_training_pipeline(config_rajagopal2023())
