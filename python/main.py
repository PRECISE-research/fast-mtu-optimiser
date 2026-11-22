"""Python port of matlab/main.m -- example end-to-end script for Rajagopal2023."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config.config_rajagopal2023 import config_rajagopal2023
from deployment.optimised_model_mtu import optimised_model_mtu
from run_fitting import run_fitting

if __name__ == "__main__":
    cfg = config_rajagopal2023()

    # from run_training_pipeline import run_training_pipeline
    # run_training_pipeline(cfg)  # uncomment to (re)generate training data -- can take hours

    run_fitting(cfg)

    scaled_test_path = Path(__file__).resolve().parents[1] / "matlab" / "scaled_test.osim"
    optimised_model_mtu(str(scaled_test_path), "Raja", height=1.75, mass=97.8,
                         opt_mtu=True, scale_strength=True, plot_results=True)
