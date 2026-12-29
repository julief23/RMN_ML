#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from pathlib import Path
import argparse
import ast
import os
import subprocess
import sys
import pandas as pd


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-files", nargs="+", required=True)
    parser.add_argument("--output-standard", required=True)
    parser.add_argument("--output-pure-shift", required=True)
    args = parser.parse_args()

    all_rows = []

    for file in args.input_files:
        path = Path(file)

        if not path.exists():
            print(f"Warning: fichier absent ignoré : {path}")
            continue

        df = pd.read_csv(path)

        if "nmr_type" not in df.columns:
            print(f"Warning: colonne nmr_type absente dans {path}")
            continue

        all_rows.append(df)

    if all_rows:
        merged = pd.concat(all_rows, ignore_index=True)
    else:
        merged = pd.DataFrame(columns=[
            "compound",
            "nmr_type",
            "title",
            "slope",
            "intercept",
            "r2",
            "rmse",
            "equation",
            "n_points",
            "status",
        ])

    merged["nmr_type_clean"] = (
        merged["nmr_type"]
        .astype(str)
        .str.lower()
        .str.replace("rmn", "", regex=False)
        .str.strip()
    )

    standard_df = merged[
        merged["nmr_type_clean"].str.contains("standard", regex=False, na=False)
    ].copy()

    pure_shift_df = merged[
        merged["nmr_type_clean"].str.contains("pure shift", regex=False, na=False)
    ].copy()

    standard_df = standard_df.drop(columns=["nmr_type_clean"], errors="ignore")
    pure_shift_df = pure_shift_df.drop(columns=["nmr_type_clean"], errors="ignore")

    output_standard = Path(args.output_standard)
    output_pure_shift = Path(args.output_pure_shift)

    output_standard.parent.mkdir(parents=True, exist_ok=True)
    output_pure_shift.parent.mkdir(parents=True, exist_ok=True)

    standard_df.to_csv(output_standard, index=False)
    pure_shift_df.to_csv(output_pure_shift, index=False)

    print(f"CSV Standard créé : {output_standard}")
    print(f"CSV Pure shift créé : {output_pure_shift}")


PROJECT_DIR = Path(
    os.environ.get("CALIBRATION_PROJECT_DIR", "/mnt/c/Users/juliefares/Desktop/projet_calibration")
)


def load_config(path: Path) -> dict:
    config = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if not sep:
            continue
        value = value.strip()
        try:
            parsed = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            parsed = value.strip('"').strip("'")
        config[key.strip()] = parsed
    return config


def run_pipeline():
    if not PROJECT_DIR.is_dir():
        raise SystemExit(f"Project directory not found: {PROJECT_DIR}")
    os.chdir(PROJECT_DIR)

    config = load_config(Path("config/config.yaml"))

    DATA_DIR = Path(config.get("data_dir", "data"))
    RESULTS_DIR = Path(config.get("results_dir", "results"))

    COMPOUNDS = sorted([
        p.name.replace("-Reference", "")
        for p in DATA_DIR.glob("*-Reference")
        if p.is_dir()
    ])

    input_files = [
        str(RESULTS_DIR / "calibration" / compound / f"calibration_{compound}_summary.csv")
        for compound in COMPOUNDS
    ]
    standard_csv = RESULTS_DIR / "calibration" / "all_compounds_standard_calibration_parameters.csv"
    pure_shift_csv = RESULTS_DIR / "calibration" / "all_compounds_pure_shift_calibration_parameters.csv"
    standard_csv.parent.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        [
            sys.executable,
            os.path.abspath(__file__),
            "--__merge_cli__",
            "--input-files", *input_files,
            "--output-standard", str(standard_csv),
            "--output-pure-shift", str(pure_shift_csv),
        ],
        check=True,
    )


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--__merge_cli__":
        sys.argv.pop(1)
        main()
    else:
        run_pipeline()
