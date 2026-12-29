#!/usr/bin/env python3
"""Run the complete calibration pipeline in order (scripts 1, 1b, 2-5)."""
from pathlib import Path
import os
import subprocess
import sys

BASE = Path(__file__).resolve().parent
SCRIPTS = [
    "1_plot_spectra.py",
    "1b_process_metadata.py",
    "2_extract_concentrations.py",
    "3_plot_compound_calibration.py",
    "4_merge_calibration_parameters.py",
    "5_plot_grid_calibration.py",
]

def main():
    env = dict(os.environ)
    env["CALIBRATION_PROJECT_DIR"] = str(BASE)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for script in SCRIPTS:
        print(f"running {script}", flush=True)
        subprocess.run([sys.executable, "-B", str(BASE / script)], cwd=BASE, env=env, check=True)

if __name__ == "__main__":
    main()
