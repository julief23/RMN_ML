#!/usr/bin/env python3
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("V2_DATA_DIR") or (BASE_DIR / "data"))
PYTHON_BIN = os.environ.get("PYTHON_BIN") or sys.executable
PLOT_SCRIPT = BASE_DIR / "plot_new.py"

REF_GUESS = "-3.0"
REF_WINDOW = "0.4"
REF_TARGET = "0.0"
PEAK_SIGN = "positive"
LINEWIDTH = "0.8"
TSP_INTEGRAL_MIN = "-0.05"
TSP_INTEGRAL_MAX = "0.05"


def main() -> None:
    reference_dirs = sorted(
        path
        for path in (DATA_DIR / "metadata").glob("*-Reference")
        if path.is_dir()
    )

    for reference_dir in reference_dirs:
        compound_ref = reference_dir.name
        reference_files = sorted(
            path
            for path in reference_dir.glob("*.dx")
            if not path.name.startswith("._")
        )

        for input_path in reference_files:
            sample = input_path.stem
            png = (
                BASE_DIR
                / "results"
                / "plots_full"
                / "references"
                / compound_ref
                / f"{sample}.png"
            )
            csv = (
                BASE_DIR
                / "results"
                / "normalized_csv"
                / "references"
                / compound_ref
                / f"{sample}.csv"
            )
            log = (
                BASE_DIR
                / "logs"
                / "plot_full_references"
                / compound_ref
                / f"{sample}.log"
            )

            png.parent.mkdir(parents=True, exist_ok=True)
            csv.parent.mkdir(parents=True, exist_ok=True)
            log.parent.mkdir(parents=True, exist_ok=True)

            command = [
                PYTHON_BIN,
                str(PLOT_SCRIPT),
                str(input_path),
                "--ppm",
                "--auto-ref",
                "--ref-guess",
                REF_GUESS,
                "--ref-window",
                REF_WINDOW,
                "--ref-target",
                REF_TARGET,
                "--peak-sign",
                PEAK_SIGN,
                "--linewidth",
                LINEWIDTH,
                "--full-spectrum",
                "--hide-negative-intensities",
                "--tsp-integral-min",
                TSP_INTEGRAL_MIN,
                "--tsp-integral-max",
                TSP_INTEGRAL_MAX,
                "--normalized-csv",
                str(csv),
                "--output",
                str(png),
            ]

            with log.open("w", encoding="utf-8") as log_handle:
                result = subprocess.run(
                    command,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                )

            if result.returncode != 0:
                raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
