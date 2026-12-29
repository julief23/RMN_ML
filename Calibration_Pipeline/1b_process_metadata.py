#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Concentration metadata processing from the May workbook (pipeline step 1b).

Reads the workbook directly:
- ``Reference Library Data Analysis``: Pure shift and Standard sample rows.
- ``Sample Preparation``: prepared concentration levels per compound.

It validates sample IDs, detects missing or inconsistent assignments, recovers
missing Leucine and Phenylalanine concentrations from the workbook, and applies
the documented Methionine Pure shift reassignment as an explicit rule. All
corrections are logged. ``2_extract_concentrations.py`` imports these functions
directly; no correction CSV or intermediate metadata file is used.
"""

from __future__ import annotations

import ast
import logging
import math
import os
import sys
from pathlib import Path

import pandas as pd

LOGGER_NAME = "calibration.metadata"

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

SAMPLE_PREP_LABEL_MAP = {
    "ALANINE": "Ala",
    "LACTATE": "Lac",
    "GLUCOSE": "Glc",
    "ARG": "Arg",
    "GLN": "Gln",
    "GLU": "Glu",
    "ASN": "Asn",
    "IIE": "Ile",
    "ILE": "Ile",
    "LEU": "Leu",
    "PHE": "Phe",
    "ASP": "Asp",
    "MET": "Met",
    "VAL": "Val",
    "TYR": "Tyr",
}

# Documented Methionine Pure shift reassignment (SAMPLE_ID_MISMATCH_RESOLUTION.md):
# the Reference Library pure-shift block skips the 0.625 mM level, so pure-shift
# sample IDs 40-80 are aligned to Sample Preparation levels 4-8 (1-based).
METHIONINE_PURE_SHIFT_REASSIGNMENT = {
    40: 4,
    50: 5,
    60: 6,
    70: 7,
    80: 8,
}


def get_logger() -> logging.Logger:
    logger = logging.getLogger(LOGGER_NAME)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("[metadata] %(levelname)s: %(message)s"))
        logger.addHandler(handler)
        logger.propagate = False
    return logger


def _same_concentration(a, b, rel_tol=1e-9, abs_tol=1e-12) -> bool:
    if a is None or b is None:
        return False
    return math.isclose(float(a), float(b), rel_tol=rel_tol, abs_tol=abs_tol)


def _match_level(value, levels, rel_tol=1e-6):
    if value is None:
        return None
    for idx, entry in enumerate(levels, start=1):
        if math.isclose(
            float(value), float(entry["concentration"]), rel_tol=rel_tol, abs_tol=1e-9
        ):
            return idx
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

        pure_name = find_first_reference_name(row.iloc[0:13], prefix)
        pure_conc = (
            to_float_or_none(row.iloc[pure_conc_col])
            if df.shape[1] > pure_conc_col
            else None
        )
        if pure_name is not None and pure_conc is not None:
            sample_id = sample_id_from_reference_name(pure_name)
            if sample_id is not None:
                pure_rows[sample_id] = (pure_name, pure_conc)

        standard_name = find_first_reference_name(row.iloc[13:], prefix)
        standard_conc = (
            to_float_or_none(row.iloc[standard_conc_col])
            if df.shape[1] > standard_conc_col
            else None
        )
        if standard_name is not None and standard_conc is not None:
            sample_id = sample_id_from_reference_name(standard_name)
            if sample_id is not None:
                standard_rows[sample_id] = (standard_name, standard_conc)

    return pure_rows, standard_rows


def parse_sample_preparation(df: pd.DataFrame) -> dict:
    sections = {}
    starts = []
    for i in range(len(df)):
        val = df.iat[i, 17] if df.shape[1] > 17 else None
        if isinstance(val, str) and val.strip().upper().startswith("REFERENCE"):
            label = val.strip()[len("REFERENCE"):].strip().strip("- ").upper()
            code = SAMPLE_PREP_LABEL_MAP.get(label)
            if code is not None:
                starts.append((i, code))
    starts.append((len(df), None))

    for k in range(len(starts) - 1):
        row_start, code = starts[k]
        row_end = starts[k + 1][0]
        levels = []
        for r in range(row_start + 1, min(row_end, row_start + 25)):
            name = df.iat[r, 17] if df.shape[1] > 17 else None
            conc = df.iat[r, 18] if df.shape[1] > 18 else None
            if (
                isinstance(name, str)
                and name.strip() != "Sample Name"
                and pd.notna(conc)
            ):
                levels.append({
                    "label": name.strip(),
                    "concentration": float(conc),
                })
        if levels:
            sections[code] = levels
    return sections


def load_workbook(excel_path: Path) -> dict:
    excel_path = Path(excel_path)
    reference_library = pd.read_excel(
        excel_path, sheet_name="Reference Library Data Analysis", header=None
    )
    sample_preparation = pd.read_excel(
        excel_path, sheet_name="Sample Preparation", header=None
    )
    return {
        "reference_library": reference_library,
        "sample_preparation": parse_sample_preparation(sample_preparation),
    }


def _find_paired_mismatches(pure_rows, standard_rows):
    mismatches = []
    for sid in sorted(pure_rows):
        std = standard_rows.get(sid + 1)
        if std is None:
            continue
        pure_conc = pure_rows[sid][1]
        std_conc = std[1]
        if pure_conc is not None and std_conc is not None:
            if not math.isclose(
                float(pure_conc), float(std_conc), rel_tol=1e-6, abs_tol=1e-9
            ):
                mismatches.append((sid, pure_conc, sid + 1, std_conc))
    return mismatches


def _apply_methionine_pure_shift_reassignment(
    pure_rows, standard_rows, prepared_levels, logger
):
    corrections = []
    if not prepared_levels:
        logger.warning(
            "Methionine Pure shift reassignment rule skipped: no Sample Preparation levels found"
        )
        return corrections

    logger.info(
        "Applying documented Methionine Pure shift reassignment rule: "
        "sample IDs 40-80 -> Sample Preparation levels 4-8"
    )
    for sample_id, level_number in sorted(METHIONINE_PURE_SHIFT_REASSIGNMENT.items()):
        if not (1 <= level_number <= len(prepared_levels)):
            logger.warning(
                f"Methionine Pure shift reassignment rule skipped for sample {sample_id}: "
                f"level {level_number} not present in Sample Preparation"
            )
            continue
        entry = prepared_levels[level_number - 1]
        new_conc = entry["concentration"]
        old_name, old_conc = pure_rows.get(sample_id, (None, None))
        if old_conc is not None and _same_concentration(old_conc, new_conc):
            continue
        excel_name = old_name or f"Xi-Reference-Met-{sample_id}"
        pure_rows[sample_id] = (excel_name, new_conc)
        old_desc = "missing" if old_conc is None else str(old_conc)
        paired = standard_rows.get(sample_id + 1)
        paired_note = (
            f"; paired standard {sample_id + 1} = {paired[1]}"
            if paired is not None
            else ""
        )
        message = (
            f"Methionine Pure shift reassignment rule (explicit): sample {sample_id} "
            f"{old_desc} -> {new_conc} mM from Sample Preparation level {level_number} "
            f"({entry['label']}){paired_note}"
        )
        logger.info(message)
        corrections.append({
            "compound": "Methionine",
            "compound_code": "Met",
            "nmr_type": "Pure shift",
            "sample_number": sample_id,
            "old_concentration": old_conc,
            "new_concentration": new_conc,
            "rule": "methionine_pure_shift_reassignment",
            "source": message,
        })
    return corrections


def _recover_missing_concentrations(
    pure_rows, standard_rows, prepared_levels, available_sample_ids,
    compound_code, compound_name, logger
):
    corrections = []
    if available_sample_ids is None or not prepared_levels:
        return corrections

    levels = [entry["concentration"] for entry in prepared_levels]
    mode_specs = [
        ("Pure shift", pure_rows, standard_rows, 0, 1),
        ("Standard", standard_rows, pure_rows, 1, -1),
    ]
    for mode_label, rows, paired_rows, suffix_mod, paired_offset in mode_specs:
        available_mode = sorted(
            sid for sid in available_sample_ids if sid % 10 == suffix_mod
        )
        missing_ids = [sid for sid in available_mode if sid not in rows]
        for sample_id in missing_ids:
            candidate = None
            source = None
            paired = paired_rows.get(sample_id + paired_offset)
            if paired is not None and paired[1] is not None:
                paired_level = _match_level(paired[1], prepared_levels)
                if paired_level is not None:
                    candidate = paired[1]
                    paired_label = "standard" if suffix_mod == 0 else "Pure shift"
                    source = (
                        f"paired {paired_label} sample {sample_id + paired_offset} "
                        f"(Sample Preparation level {paired_level})"
                    )
            if candidate is None:
                used_levels = set()
                for _, value in rows.values():
                    level_idx = _match_level(value, prepared_levels)
                    if level_idx is not None:
                        used_levels.add(level_idx)
                remaining = [
                    k for k in range(1, len(levels) + 1) if k not in used_levels
                ]
                if len(remaining) == 1:
                    level_number = remaining[0]
                    entry = prepared_levels[level_number - 1]
                    candidate = entry["concentration"]
                    source = (
                        f"remaining Sample Preparation level {level_number} "
                        f"({entry['label']})"
                    )
            if candidate is None:
                logger.warning(
                    f"{compound_name} ({compound_code}) {mode_label}: spectrum present for "
                    f"sample {sample_id} but concentration could not be recovered from "
                    "the workbook"
                )
                continue
            excel_name = f"Xi-Reference-{compound_code}-{sample_id}"
            rows[sample_id] = (excel_name, candidate)
            message = (
                f"{compound_name}: recovered missing {mode_label} sample {sample_id} = "
                f"{candidate} mM from {source}"
            )
            logger.info(message)
            corrections.append({
                "compound": compound_name,
                "compound_code": compound_code,
                "nmr_type": mode_label,
                "sample_number": sample_id,
                "old_concentration": None,
                "new_concentration": candidate,
                "rule": "recovered_missing_assignment",
                "source": message,
            })
    return corrections


def process_compound_metadata(
    workbook: dict,
    compound_code: str,
    compound_name: str,
    concentration_kind: str,
    available_sample_ids=None,
) -> dict:
    logger = get_logger()
    reference_library = workbook["reference_library"]
    prepared_levels = workbook["sample_preparation"].get(compound_code, [])
    levels = [entry["concentration"] for entry in prepared_levels]

    pure_rows, standard_rows = get_compound_rows(
        reference_library, compound_code, concentration_kind
    )
    corrections = []
    warnings = []
    label = f"{compound_name} ({compound_code})"

    def warn(message):
        warnings.append(message)
        logger.warning(message)

    for mode_label, rows, suffix_mod in [
        ("Pure shift", pure_rows, 0),
        ("Standard", standard_rows, 1),
    ]:
        for sid in sorted(rows):
            if sid % 10 != suffix_mod:
                warn(
                    f"{label} {mode_label}: sample ID {sid} does not follow the "
                    f"expected suffix rule (ends with {suffix_mod})"
                )

    if prepared_levels:
        for mode_label, rows in [
            ("Pure shift", pure_rows),
            ("Standard", standard_rows),
        ]:
            used_levels = set()
            unmatched = []
            for sid, (_, value) in sorted(rows.items()):
                level_idx = _match_level(value, prepared_levels)
                if level_idx is None:
                    unmatched.append((sid, value))
                else:
                    used_levels.add(level_idx)
            if unmatched:
                warn(
                    f"{label} {mode_label}: concentrations not found in Sample Preparation: "
                    + ", ".join(f"sample {sid}={value}" for sid, value in unmatched)
                )
            missing_levels = [
                k for k in range(1, len(levels) + 1) if k not in used_levels
            ]
            if missing_levels:
                details = ", ".join(
                    f"level {k} ({prepared_levels[k - 1]['label']}="
                    f"{prepared_levels[k - 1]['concentration']})"
                    for k in missing_levels
                )
                warn(
                    f"{label} {mode_label}: missing assignment for Sample Preparation "
                    f"{details}"
                )
    else:
        warn(f"{label}: no Sample Preparation block found in the workbook")

    if available_sample_ids is not None:
        available_sample_ids = {int(sid) for sid in available_sample_ids}
        for mode_label, rows, suffix_mod in [
            ("Pure shift", pure_rows, 0),
            ("Standard", standard_rows, 1),
        ]:
            available_mode = {
                sid for sid in available_sample_ids if sid % 10 == suffix_mod
            }
            missing_in_sheet = sorted(available_mode - set(rows))
            sheet_without_spectrum = sorted(set(rows) - available_mode)
            if missing_in_sheet:
                warn(
                    f"{label} {mode_label}: spectrum present but missing from Reference "
                    f"Library for samples {missing_in_sheet}"
                )
            if sheet_without_spectrum:
                warn(
                    f"{label} {mode_label}: Reference Library entries without a spectrum/log: "
                    f"{sheet_without_spectrum}"
                )

    initial_mismatches = _find_paired_mismatches(pure_rows, standard_rows)
    if initial_mismatches:
        details = ", ".join(
            f"PS {sid}={pure_conc} vs STD {std_id}={std_conc}"
            for sid, pure_conc, std_id, std_conc in initial_mismatches
        )
        warn(f"{label}: inconsistent paired concentrations detected: {details}")

    if compound_code == "Met":
        corrections.extend(
            _apply_methionine_pure_shift_reassignment(
                pure_rows, standard_rows, prepared_levels, logger
            )
        )

    corrections.extend(
        _recover_missing_concentrations(
            pure_rows,
            standard_rows,
            prepared_levels,
            available_sample_ids,
            compound_code,
            compound_name,
            logger,
        )
    )

    final_mismatches = _find_paired_mismatches(pure_rows, standard_rows)
    if final_mismatches:
        details = ", ".join(
            f"PS {sid}={pure_conc} vs STD {std_id}={std_conc}"
            for sid, pure_conc, std_id, std_conc in final_mismatches
        )
        warn(f"{label}: inconsistent paired concentrations remain unchanged: {details}")

    if available_sample_ids is not None:
        for mode_label, rows, suffix_mod in [
            ("Pure shift", pure_rows, 0),
            ("Standard", standard_rows, 1),
        ]:
            available_mode = {
                sid for sid in available_sample_ids if sid % 10 == suffix_mod
            }
            unresolved_missing = sorted(available_mode - set(rows))
            if unresolved_missing:
                warn(
                    f"{label} {mode_label}: unresolved missing assignments for spectra "
                    f"{unresolved_missing}"
                )

    return {
        "compound": compound_name,
        "compound_code": compound_code,
        "prepared_levels": prepared_levels,
        "pure_rows": pure_rows,
        "standard_rows": standard_rows,
        "corrections": corrections,
        "warnings": warnings,
    }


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


def run_validation():
    if not PROJECT_DIR.is_dir():
        raise SystemExit(f"Project directory not found: {PROJECT_DIR}")
    os.chdir(PROJECT_DIR)

    config = load_config(Path("config/config.yaml"))
    data_dir = Path(config.get("data_dir", "data"))
    logs_dir = Path(config.get("logs_dir", "logs"))
    excel_file = Path(config.get("excel_file", "data/2_Analytical Chemistry Data.xlsx"))
    concentration_kind = config.get("concentration_kind", "sample_preparation")
    extension = config.get("extension", ".dx")

    logger = get_logger()
    log_path = logs_dir / "1b_process_metadata.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s: %(message)s")
    )
    logger.addHandler(file_handler)

    try:
        logger.info(f"Workbook source: {excel_file}")
        workbook = load_workbook(excel_file)
        compounds = sorted(
            p.name[: -len("-Reference")]
            for p in data_dir.glob("*-Reference")
            if p.is_dir()
        )
        total_corrections = 0
        total_warnings = 0
        for compound in compounds:
            compound_code = COMPOUND_CODE_MAP[compound]
            available = {
                int(f.stem)
                for f in (data_dir / f"{compound}-Reference").glob(f"*{extension}")
                if f.stem.isdigit()
            }
            metadata = process_compound_metadata(
                workbook,
                compound_code,
                compound,
                concentration_kind,
                available_sample_ids=available,
            )
            total_corrections += len(metadata["corrections"])
            total_warnings += len(metadata["warnings"])
            logger.info(
                f"{compound}: metadata processed "
                f"({len(metadata['pure_rows'])} Pure shift, "
                f"{len(metadata['standard_rows'])} Standard, "
                f"{len(metadata['corrections'])} correction(s))"
            )
        logger.info(
            f"Metadata validation complete: {len(compounds)} compounds, "
            f"{total_corrections} correction(s), {total_warnings} warning(s). "
            f"Log saved to {log_path}"
        )
    finally:
        logger.removeHandler(file_handler)
        file_handler.close()


if __name__ == "__main__":
    run_validation()
