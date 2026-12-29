# NMR calibration pipeline — how to run

The five scripts are run in order, one after the other. Each script reads the outputs of
the previous step and writes new files under `results/` and `logs/`.

## Setup

- Activate the local environment (Python 3.11, numpy ≥ 2.0, pandas, matplotlib,
  scipy, scikit-learn, nmrglue, openpyxl):

  ```bash
  cd /home/juliefares/PhD/Magnolia-AI/opencode_cc_mem/projects/NMR_rebuild
  source .venv/bin/activate
  ```

- The scripts read `config/config.yaml` (paths, peak-region CSVs, Excel file,
  plot margins, `concentration_kind`). By default they use the Windows copy at
  `/mnt/c/Users/juliefares/Desktop/projet_calibration`. To run on the local
  copy in this folder, set:

  ```bash
  export CALIBRATION_PROJECT_DIR="$PWD"
  ```

- Input data layout: `data/<Compound>-Reference/*.dx` (one folder per compound;
  file numbers ending in `0` are Pure Shift, ending in `1` are Standard),
  `data/metadata/peak_regions_{standard,pure_shift}.csv`, and
  `data/2_Analytical Chemistry Data.xlsx`.

## Run all scripts in order

```bash
python 1_plot_spectra.py
python 1b_process_metadata.py
python 2_extract_concentrations.py
python 3_plot_compound_calibration.py
python 4_merge_calibration_parameters.py
python 5_plot_grid_calibration.py
```

Script 1 is the slow step (~8 minutes for all 14 compounds). Everything else
takes seconds. `run_pipeline.py` runs all six scripts with the same interpreter.

## Script 1 — `1_plot_spectra.py`

**Purpose:** for every `.dx` spectrum, re-reference, baseline-correct, integrate
the compound signal (and the 0 ppm reference signal), save a zoomed plot and
write a log with the integral.

**Input:**
- `data/<Compound>-Reference/<sample>.dx` (all compounds and samples)
- `data/metadata/peak_regions_standard.csv` and
  `peak_regions_pure_shift.csv`
- `config/config.yaml` (reference guess/window, integration bounds, margins)

**Output:**
- `results/plots_new/<Compound>-Reference/<sample>.png` (compound-signal plot)
- `results/plots_new/<Compound>-Reference/<sample>_0.png` (0 ppm reference plot)
- `logs/<Compound>/plot_<sample>.log` and `plot_<sample>_0.log` (contain the
  `Integral : ...` value)
- `results/plots_new/<Compound>-Reference/.plots_done` (marker file)

## Script 1b — `1b_process_metadata.py`

**Purpose:** process all concentration metadata directly from the May workbook.
The module validates sample IDs, detects missing or inconsistent assignments,
recovers the verified Leucine and Phenylalanine concentrations from the
workbook, and applies the documented Methionine Pure shift reassignment rule.
All corrections are logged. `2_extract_concentrations.py` imports these
functions directly; no correction CSV or intermediate metadata file is used.

**Input:**
- `data/2_Analytical Chemistry Data.xlsx` (sheets `Reference Library Data
  Analysis` and `Sample Preparation`)
- `data/<Compound>-Reference/*.dx` (sample IDs present on disk)
- `config/config.yaml` (`excel_file`, `concentration_kind`)

**Output:**
- `logs/1b_process_metadata.log` (validation report and every applied
  correction with its source)

## Script 2 — `2_extract_concentrations.py`

**Purpose:** pair each log's integral with the matching concentration from the
Excel workbook and compute the final integral used for calibration.

**Input:**
- `logs/<Compound>/plot_*.log` from script 1
- `data/2_Analytical Chemistry Data.xlsx` processed by the functions in
  `1b_process_metadata.py` (sheet `Reference Library Data Analysis`; numeric
  Standard concentration is column S, index 18)
- `config/config.yaml` (`excel_file`, `concentration_kind`)

**Output**

For each compound, in `results/calibration/<Compound>/`:
- `<Compound>_concentrations.csv` (all samples: concentration, analyte
  integral `integral_log`, reference integral `integral_log_0`,
  `integral_log_0_x2`)
- `<Compound>_concentrations_pure_shift.csv`
- `<Compound>_concentrations_standard.csv`

## Script 3 — `3_plot_compound_calibration.py`

**Purpose:** fit the linear regression (concentration vs final integral) for
each compound and NMR mode, save the calibration plots and per-compound
statistics.

**Input:**
- `results/calibration/<Compound>/<Compound>_concentrations.csv` from script 2

**Output**

For each compound, in `results/calibration/<Compound>/`:
- `calibration_<Compound>_pure_shift.png`
- `calibration_<Compound>_standard.png`
- `calibration_<Compound>_summary.csv` (slope, intercept, R², RMSE, equation,
  n_points, status)
- `<Compound>_pure_shift_points.csv`, `<Compound>_standard_points.csv`
- `<Compound>_with_final_integral.csv`, `<Compound>_raw_input_copy.csv`

## Script 4 — `4_merge_calibration_parameters.py`

**Purpose:** collect the per-compound summary CSVs into two global parameter
tables, one per NMR mode.

**Input:**
- `results/calibration/<Compound>/calibration_<Compound>_summary.csv` from
  script 3

**Output:**
- `results/calibration/all_compounds_standard_calibration_parameters.csv`
- `results/calibration/all_compounds_pure_shift_calibration_parameters.csv`

## Script 5 — `5_plot_grid_calibration.py`

**Purpose:** assemble the 14 per-compound calibration plots into one combined
grid image per NMR mode.

**Input:**
- `results/calibration/<Compound>/calibration_<Compound>_{pure_shift,standard}.png`
  from script 3

**Output:**
- `results/calibration/all_pure_shift_grid.png`
- `results/calibration/all_standard_grid.png`

## Notes

- Scripts 3 and 5 must be rerun after any change to the plotting style.
- Do not edit `results/` or `logs/` by hand; rerun the relevant script instead.
- In script 2, concentrations are matched to log files by sample ID (the
  number in the `.dx` filename) parsed from the Excel reference names, not by
  row order. Unmatched IDs are reported as warnings (see `MATCHING_FIX_REPORT.md`).
- `config/config.yaml` supports `excluded_samples` (entries `Compound:sample_id`)
  to exclude documented defective calibration points. Currently
  `["Glucose:10"]` is excluded; see `GLUCOSE_10DX_INVESTIGATION.md`.
- Concentration metadata validation, Leucine/Phenylalanine recovery and the
  explicit Methionine Pure shift reassignment rule are implemented in
  `1b_process_metadata.py` from the May workbook; every correction is logged to
  `logs/1b_process_metadata.log`. No correction CSV is used. See
  `SAMPLE_ID_MISMATCH_RESOLUTION.md` for the evidence and remaining gaps.
- `glucose_10dx_comparison.py` regenerates the with/without comparison under
  `results/glucose_10dx_comparison/` from the saved point tables.
- `validation/OG_reproduction_and_corrections.md` documents the faithful
  reproduction of Manon's original calibration logic against the OG archive,
  the workbook-version/snapshot differences and the justified corrections.
- `validation/PROVENANCE_TRACE.md` (plus `PROVENANCE_ALL_POINTS.md` and
  `validation/comparison/provenance_trace_all_points.csv`) traces the exact
  workbook cell, sample ID, log file and snapshot behind every concentration
  and integral value in the 28 archived calibration curves.
  `validation/reproduce_og_calibration.py` reruns the OG comparison against the
  copied inputs under `validation/inputs/`.
- Script 2 locates the concentration columns from the workbook header
  (`Sample Preparation Concentration` / `Finally concentration`) instead of a
  fixed index, so both the April 2026 workbook (column 17 for Standard) and the
  May 2026 workbook (column 18) are handled.
- `FINAL_VALIDATION_REPORT.md` is the final validation summary (overall trends,
  28-curve comparison with Manon's archived results, remaining limitations).
- `run_pipeline.py` runs the complete calibration workflow (scripts 1, 1b,
  2–5) from the raw `.dx` spectra using the same Python interpreter
  (`python run_pipeline.py`).
