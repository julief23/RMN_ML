#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import ast
import os
import re
import subprocess
import sys
from pathlib import Path
import pandas as pd


def extract_integral(log_file: Path):
    if not log_file.exists():
        return None

    txt = log_file.read_text(errors="ignore")
    m = re.search(r"Integral\s*:\s*([0-9eE+.\-]+)", txt)
    if m:
        return float(m.group(1))
    return None


def to_float_or_none(x):
    try:
        if pd.isna(x):
            return None
        return float(x)
    except (TypeError, ValueError):
        return None


def get_compound_block(df: pd.DataFrame, compound_code: str):
    aliases = [compound_code]
    if compound_code == "Ile":
        aliases.extend(["IIe", "Ile", "ILE"])

    for i in range(len(df)):
        val = df.iloc[i, 1] if df.shape[1] > 1 else None
        if isinstance(val, str) and val.strip() in aliases:
            return i

    raise ValueError(
        f"Bloc non trouvé pour le composé {compound_code} dans la feuille Excel. "
        f"Aliases testés: {aliases}"
    )


def find_first_reference_name(row_values, prefix):
    for v in row_values:
        if isinstance(v, str):
            vv = v.strip()
            if vv.startswith(prefix):
                return vv
    return None


def sample_id_from_reference_name(reference_name: str):
    """Extrait l'identifiant numérique du sample (suffixe après le dernier '-')."""
    if not reference_name:
        return None
    suffix = str(reference_name).strip().rsplit("-", 1)[-1]
    try:
        return int(suffix)
    except (TypeError, ValueError):
        return None


def find_concentration_column(
    df: pd.DataFrame,
    row_start: int,
    row_end: int,
    col_start: int,
    col_stop: int,
    keywords,
    fallback: int,
):
    """Find a concentration column from the sheet header instead of a fixed index.

    The May-2026 workbook stores the Standard sample-preparation concentration
    at column 18, while the April-2026 copy stores it at column 17. Header
    lookup handles both without guessing. Falls back to the historical column
    only if no header label is found in the first rows of the block.
    """
    stop = min(col_stop, df.shape[1])
    for r in range(row_start, min(row_start + 5, row_end)):
        for c in range(col_start, stop):
            value = df.iloc[r, c]
            if isinstance(value, str):
                norm = value.strip().lower()
                if any(k in norm for k in keywords):
                    return c
    return fallback


def get_compound_rows(df: pd.DataFrame, compound_code: str, concentration_kind: str):
    """
    Retourne deux dictionnaires indexés par identifiant de sample :
      pure_rows = {sample_id: (excel_name, concentration)}
      standard_rows = {sample_id: (excel_name, concentration)}

    L'appariement aux logs se fait par sample_id (numéro du fichier .dx),
    jamais par position dans l'Excel.
    """
    start_row = get_compound_block(df, compound_code)
    row_start = start_row
    row_end = min(start_row + 20, len(df))

    if concentration_kind == "sample_preparation":
        pure_default = 3
        pure_keywords = ["sample preparation concentration"]
    elif concentration_kind == "finally":
        pure_default = 7
        pure_keywords = ["finally concentration"]
    else:
        raise ValueError("concentration_kind must be 'sample_preparation' or 'finally'")

    pure_conc_col = find_concentration_column(
        df, row_start, row_end, 0, 13, pure_keywords, pure_default
    )
    standard_conc_col = find_concentration_column(
        df, row_start, row_end, 13, df.shape[1],
        ["sample preparation concentration"], 18
    )

    prefix = f"Xi-Reference-{compound_code}-"

    pure_rows = {}
    standard_rows = {}

    for r in range(row_start, row_end):
        row = df.iloc[r, :]

        # Partie gauche = Pure shift
        pure_name = find_first_reference_name(row.iloc[0:13], prefix)
        pure_conc = to_float_or_none(row.iloc[pure_conc_col]) if df.shape[1] > pure_conc_col else None
        if pure_name is not None and pure_conc is not None:
            sample_id = sample_id_from_reference_name(pure_name)
            if sample_id is not None:
                pure_rows[sample_id] = (pure_name, pure_conc)

        # Partie droite = Standard
        standard_name = find_first_reference_name(row.iloc[13:], prefix)
        standard_conc = to_float_or_none(row.iloc[standard_conc_col]) if df.shape[1] > standard_conc_col else None
        if standard_name is not None and standard_conc is not None:
            sample_id = sample_id_from_reference_name(standard_name)
            if sample_id is not None:
                standard_rows[sample_id] = (standard_name, standard_conc)

    return pure_rows, standard_rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compound", required=True, help="Nom du composé, ex: Glucose")
    parser.add_argument("--compound-code", required=True, help="Code Excel, ex: Glc")
    parser.add_argument("--excel", required=True, help="Fichier Excel")
    parser.add_argument("--logs-dir", required=True, help="Dossier de logs du composé")
    parser.add_argument("--output", required=True, help="CSV global de sortie")
    parser.add_argument(
        "--concentration-kind",
        choices=["sample_preparation", "finally"],
        default="sample_preparation",
        help="Type de concentration à utiliser"
    )
    parser.add_argument(
        "--excluded-samples",
        default="",
        help="Numéros de sample à exclure, séparés par des virgules (ex: 10 ou 10,20)"
    )
    parser.add_argument(
        "--verified-concentrations-csv",
        default="config/verified_sample_concentrations.csv",
        help="CSV de concentrations vérifiées (compound, nmr_type, sample_number, concentration_mM, source)"
    )
    args = parser.parse_args()

    excluded_samples = {
        int(s.strip()) for s in str(args.excluded_samples).split(",") if s.strip()
    }

    excel_path = Path(args.excel)
    logs_dir = Path(args.logs_dir)
    output_csv = Path(args.output)

    df_excel = pd.read_excel(
        excel_path,
        sheet_name="Reference Library Data Analysis",
        header=None
    )

    pure_rows, standard_rows = get_compound_rows(
        df_excel,
        args.compound_code,
        args.concentration_kind
    )

    verified_path = Path(args.verified_concentrations_csv) if args.verified_concentrations_csv else None
    if verified_path is not None and verified_path.exists():
        overrides = pd.read_csv(verified_path)
        required = {"compound", "nmr_type", "sample_number", "concentration_mM"}
        missing = required - set(overrides.columns)
        if missing:
            raise ValueError(f"Missing columns in {verified_path}: {sorted(missing)}")
        for _, override in overrides.iterrows():
            if str(override["compound"]).strip() != args.compound:
                continue
            mode = str(override["nmr_type"]).strip().lower()
            concentration = to_float_or_none(override["concentration_mM"])
            if concentration is None:
                continue
            try:
                sample_id = int(override["sample_number"])
            except (TypeError, ValueError):
                continue
            source = override["source"] if "source" in overrides.columns and pd.notna(override["source"]) else ""
            if mode in {"pure shift", "pure_shift", "ps"}:
                excel_name = pure_rows.get(sample_id, (f"Xi-Reference-{args.compound_code}-{sample_id}", None))[0]
                pure_rows[sample_id] = (excel_name, concentration)
            elif mode == "standard":
                excel_name = standard_rows.get(sample_id, (f"Xi-Reference-{args.compound_code}-{sample_id}", None))[0]
                standard_rows[sample_id] = (excel_name, concentration)
            else:
                continue
            print(
                f"{args.compound}: override {override['nmr_type']} sample {sample_id} "
                f"-> {concentration} mM ({source})"
            )

    print(f"{args.compound}: {len(pure_rows)} références Pure shift trouvées")
    print(f"{args.compound}: {len(standard_rows)} références Standard trouvées")

    main_logs = []
    for log_file in sorted(logs_dir.glob("plot_*.log")):
        m = re.match(r"plot_(\d+)(_0)?$", log_file.stem)
        if not m:
            continue
        sample_num = int(m.group(1))
        is_zero = m.group(2) is not None
        if not is_zero:
            main_logs.append((sample_num, log_file))

    if not main_logs:
        raise ValueError(f"Aucun log principal trouvé dans {logs_dir}")

    pure_logs = sorted([(n, f) for n, f in main_logs if n % 10 == 0], key=lambda x: x[0])
    standard_logs = sorted([(n, f) for n, f in main_logs if n % 10 == 1], key=lambda x: x[0])

    if excluded_samples:
        for label, logs in [("Pure shift", pure_logs), ("Standard", standard_logs)]:
            skipped = [n for n, _ in logs if n in excluded_samples]
            if skipped:
                print(f"{args.compound}: exclusion demandée -> samples {label} {skipped}")
        pure_logs = [(n, f) for n, f in pure_logs if n not in excluded_samples]
        standard_logs = [(n, f) for n, f in standard_logs if n not in excluded_samples]

    def report_id_matching(label, logs, reference_rows):
        log_ids = {n for n, _ in logs}
        excel_ids = set(reference_rows) - excluded_samples
        missing_excel = sorted(log_ids - excel_ids)
        missing_logs = sorted(excel_ids - log_ids)
        if missing_excel:
            print(f"Warning: {args.compound} {label} -> logs sans entrée Excel: {missing_excel}")
        if missing_logs:
            print(f"Warning: {args.compound} {label} -> entrées Excel sans log: {missing_logs}")

    report_id_matching("Pure shift", pure_logs, pure_rows)
    report_id_matching("Standard", standard_logs, standard_rows)

    rows = []

    for sample_num, log_file in pure_logs:
        excel_name, concentration = pure_rows.get(sample_num, (None, None))
        log0 = logs_dir / f"plot_{sample_num}_0.log"
        integral_0 = extract_integral(log0)
        rows.append({
            "compound": args.compound,
            "compound_code": args.compound_code,
            "sample_number": sample_num,
            "excel_name": excel_name,
            "nmr_type": "Pure shift",
            "concentration_used": concentration,
            "integral_log": extract_integral(log_file),
            "integral_log_0": integral_0,
            "integral_log_0_x2": 2 * integral_0 if integral_0 is not None else None,
        })

    for sample_num, log_file in standard_logs:
        excel_name, concentration = standard_rows.get(sample_num, (None, None))
        log0 = logs_dir / f"plot_{sample_num}_0.log"
        integral_0 = extract_integral(log0)
        rows.append({
            "compound": args.compound,
            "compound_code": args.compound_code,
            "sample_number": sample_num,
            "excel_name": excel_name,
            "nmr_type": "Standard",
            "concentration_used": concentration,
            "integral_log": extract_integral(log_file),
            "integral_log_0": integral_0,
            "integral_log_0_x2": 2 * integral_0 if integral_0 is not None else None,
        })

    df_out = pd.DataFrame(rows)
    df_out = df_out.sort_values(["nmr_type", "sample_number"]).reset_index(drop=True)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df_out.to_csv(output_csv, index=False)

    pure_csv = output_csv.with_name(f"{output_csv.stem}_pure_shift.csv")
    standard_csv = output_csv.with_name(f"{output_csv.stem}_standard.csv")

    df_out[df_out["nmr_type"] == "Pure shift"].to_csv(pure_csv, index=False)
    df_out[df_out["nmr_type"] == "Standard"].to_csv(standard_csv, index=False)

    print(f"CSV global créé : {output_csv}")
    print(f"CSV Pure shift créé : {pure_csv}")
    print(f"CSV Standard créé : {standard_csv}")
    print(df_out)


PROJECT_DIR = Path(
    os.environ.get("CALIBRATION_PROJECT_DIR", "/mnt/c/Users/juliefares/Desktop/projet_calibration")
)

COMPOUND_CODE_MAP = {
    "Alanine": "Ala",
    "Arginine": "Arg",
    "Asparagine": "Asn",
    "Aspartate": "Asp",
    "Glucose": "Glc",
    "Glutamate": "Glu",
    "Glutamine": "Gln",
    "Isoleucine": "Ile",
    "Lactate": "Lac",
    "Leucine": "Leu",
    "Methionine": "Met",
    "Phenylalanine": "Phe",
    "Tyrosine": "Tyr",
    "Valine": "Val",
}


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
    LOGS_DIR = Path(config.get("logs_dir", "logs"))

    EXCEL_FILE = Path(config.get("excel_file", "data/2_Analytical Chemistry Data.xlsx"))
    CONCENTRATION_KIND = config.get("concentration_kind", "sample_preparation")
    EXCLUDED_SAMPLES = config.get("excluded_samples", [])
    VERIFIED_CONCENTRATIONS_FILE = config.get(
        "verified_concentrations_file",
        "config/verified_sample_concentrations.csv"
    )

    excluded_by_compound = {}
    for item in EXCLUDED_SAMPLES:
        compound_name, sep, sample_id = str(item).partition(":")
        if not sep:
            continue
        try:
            sample_id_int = int(sample_id)
        except ValueError:
            continue
        excluded_by_compound.setdefault(compound_name.strip(), set()).add(sample_id_int)

    COMPOUNDS = sorted([
        p.name.replace("-Reference", "")
        for p in DATA_DIR.glob("*-Reference")
        if p.is_dir()
    ])

    for compound in COMPOUNDS:
        csv_path = RESULTS_DIR / "calibration" / compound / f"{compound}_concentrations.csv"
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        logs_dir = str(LOGS_DIR / compound)
        excluded_arg = ",".join(
            str(n) for n in sorted(excluded_by_compound.get(compound, set()))
        )

        subprocess.run(
            [
                sys.executable,
                os.path.abspath(__file__),
                "--__extract_cli__",
                "--compound", str(compound),
                "--compound-code", str(COMPOUND_CODE_MAP[compound]),
                "--excel", str(EXCEL_FILE),
                "--logs-dir", logs_dir,
                "--output", str(csv_path),
                "--concentration-kind", str(CONCENTRATION_KIND),
                "--excluded-samples", excluded_arg,
                "--verified-concentrations-csv", str(VERIFIED_CONCENTRATIONS_FILE),
            ],
            check=True,
        )


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--__extract_cli__":
        sys.argv.pop(1)
        main()
    else:
        run_pipeline()
