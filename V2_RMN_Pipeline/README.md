## Overview

`~/Bureau/Manon_RMN_DATA2` is a symlink to `/media/juliefares/DATA2/juliefares/Manon_RMN_copy`. It holds the data and code from an internship project (Manon Henry, April–June 2026) on **metabolite quantification by 1H NMR** using **standard NMR** and **Pure Shift (PS) NMR**, with calibration curves and machine-learning models (PLS, DNN). All NMR spectra are 600 MHz JCAMP-DX files recorded at 300 K.

Top-level layout:

| Entry | Purpose |
|---|---|
| `read_me/` | Internship report (`HENRY_MANON-1.pdf`, 31 pages) and a French guide (`read me _).pdf`, 8 pages) explaining each folder |
| `2_Analytical Chemistry Data.xlsx` | Reference workbook: sample preparation concentrations, mixture analyses, reference library, RPMI and DLBCL extracellular-medium data |
| `All data jcamp-dx/` | Raw JCAMP-DX spectra: model mixtures and reference compounds |
| `Calibration_pipeline/` | Snakemake pipeline: peak integration and calibration curves for each reference metabolite |
| `RMN_pipeline/` | Early prototype, restricted to Glucose reference |
| `V2_RMN_pipeline/` | General full-spectrum plotting, TSP referencing, TSP-normalization, CSV export |
| `Evaluation_pipeline.zip` | Not extracted; Snakemake pipeline evaluating real mixtures by peak integration and by NNLS deconvolution |
| `Machine_Learning/` | Dataset building, data augmentation, PLS and DNN training/prediction, plus experiment result folders |
| `Bibliographie/` | Six reference PDFs on pure-shift NMR, metabolomics, NNLS and ML |
| `*.zip`, `*.tar.gz` | Archives of the pipelines and raw data (duplicate of the extracted folders) |
| `.venv/` | Python 3.13 virtual environment created on the original machine |
| `.git/` | Initialised repository with no commits yet |
| `.~lock...xlsx#` | OnlyOffice lock file; workbook is/was open elsewhere |

## Data and reference files

### `All data jcamp-dx/`
- `Model Mixtures - M1-M6 JCAMP-DX/`: **36 files** = 6 mixtures (M1–M6) × 3 replicates × 2 NMR modes. Each pair is one standard `noesygppr1d` spectrum and one Pure Shift spectrum (`result of fidadd`). File numbers run in pairs: 9/10, 12/13, 15/16, 19/20, …, 65/66.
- `Reference Raw Date JCAMP-DX/`: **202 files** across **14 metabolites** (Alanine, Arginine, Asparagine, Aspartate, Glucose, Glutamate, Glutamine, Isoleucine, Lactate, Leucine, Methionine, Phenylalanine, Tyrosine, Valine; 13–16 spectra per compound). Numbering convention: **ending in 0 = Pure Shift**, **ending in 1 = Standard** (e.g. 10/11, 20/21 … 70/71).
- **`All data jcamp-dx (2)/`** contains the exact same 238 spectra plus macOS `._*` shadow files (493 files total). The two `*.tar.gz` files are archived copies.

### `2_Analytical Chemistry Data.xlsx`
Five sheets:
1. `Sample Preparation` — masses, molar masses, prepared concentrations, dilution protocol.
2. `Model Mixture Data Analysis` — prepared vs. measured concentrations for M1–M6 in standard and pure shift modes.
3. `Reference Library Data Analysis` — concentration assignments for reference samples (used by calibration extraction).
4. `RPMI Data Analysis` — biological medium results and bias versus reference methods.
5. `Extracellular Medium of DLBCL` — CT/Sapphire recovery and concentration comparisons.

This workbook supplies the concentration labels used by `Calibration_pipeline/projet_calibration/workflow/scripts/extract_compound_concentrations.py`.

### `Bibliographie/`
Six PDFs: pure-shift NMR in metabolomics, absolute quantification by pure-shift NMR, ultra-clean pure shift 1H-NMR, combined NMR + DNN, and a multi-agent framework paper.

## Pipelines

### `Calibration_pipeline/` (`projet_calibration/`)
Snakemake workflow with conda environment `workflow/envs/nmr.yaml` (Python 3.11, numpy, scipy, pandas, matplotlib, scikit-learn, openpyxl, nmrglue).

- **Inputs**: `data/<Compound>-Reference/*.dx` (same 202 reference spectra), `data/metadata/peak_regions_standard.csv` and `peak_regions_pure_shift.csv` (per-compound integration windows), `data/2_Analytical Chemistry Data.xlsx`.
- **Scripts** (`workflow/scripts/`):
  - `plot_new.py` — reads JCAMP-DX, auto-references TSP to 0 ppm, integrates the compound-specific window, baseline-corrects, and produces zoomed and TSP-region plots.
  - `extract_compound_concentrations.py` — reads integrals from logs and concentrations from the Excel workbook.
  - `plot_compound_calibration.py` — linear fit, R², RMSE, calibration plots.
  - `merge_calibration_parameters.py` — merges all compounds into global parameter tables.
  - `plot_grid_calibration.py` — assembles per-compound curve grids.
- **Outputs**:
  - `results/plots_new/<Compound>-Reference/*.png` — 404 plots + 14 `.plots_done` markers.
  - `results/calibration/<Compound>/` — concentration CSVs, pure-shift/standard points, `calibration_<Compound>_{standard,pure_shift}.png`, summary CSVs.
  - `results/calibration/all_compounds_{standard,pure_shift}_calibration_parameters.csv` — slope, intercept, R², RMSE, equation, number of points.
  - `results/calibration/all_standard_grid.png`, `all_pure_shift_grid.png`.
  - `logs/` — integration logs parsed by the extraction script.

### `RMN_pipeline/` (`projet_RMN/`)
A simpler/older prototype. Its `config/config.yaml` points only to `data/Glucose-Reference`; scripts include `plot_new.py`, `glucose_concentrations_from_logs.py`, `plot_glucose_calibration.py`, and extra concentration/calibration scripts. `results/plots_new/Glucose-Reference/` contains 28 plots for 14 glucose spectra, and `results/calibration_glucose/` holds the calibration curve. `peak_regions.csv` and `glucose_concentrations_from_logs.csv` are accompanying tables. The readme warns that `10.dx` is problematic. Other compound folders exist in `data/` but are not used by this config.

### `V2_RMN_pipeline/` (`projet_V2_RMN_pipeline/`)
Generalises full-spectrum processing for both mixtures and references.

- **Inputs**: `data/*.dx` (36 mixtures), `data/metadata/*-Reference/*.dx` (202 references), plus copies of the calibration parameter CSV files.
- **Script**: `workflow/scripts/plot_new.py` (extended version).
- **Workflow**: `plot_full_mixture_spectrum` and `plot_full_reference_spectrum` rules; auto-reference TSP, integrate TSP (−0.05 to 0.05 ppm), divide intensities by the TSP integral, export normalized CSV.
- **Outputs**:
  - `results/plots_full/mixtures/` (36 PNG) and `results/plots_full/references/<Compound>-Reference/` (202 PNG).
  - `results/normalized_csv/mixtures/` (36 CSV) and `results/normalized_csv/references/` (202 CSV); columns: `ppm, intensity, tsp_integral, intensity_divided_by_tsp_integral`.
  - `logs/` (238 logs).

### `Evaluation_pipeline.zip` (not extracted)
Contains `Evaluation_pipeline/projet_evaluation/` with a Snakefile, config, scripts and results. It evaluates the real mixture spectra by two independent methods:
- `evaluate_mixture.py` — integral + calibration-curve quantification per mixture → `results/tables/*_quantification.csv`, `results/plots/*.png`, merged `results/evaluation/all_quantifications.csv` and concentration matrices.
- `evaluate_mixture_nnls.py` — NNLS deconvolution against a reference library built by `build_reference_library.py` → `results/nnls/` coefficients, reconstructions, metrics, matrices.
- Config excludes Asparagine and Aspartate, uses ppm range 0.5–8.0, excludes regions `-0.1:0.1,4.6:5.0`, and keeps backups of earlier runs. 36 sample spectra, 36 evaluation plots, 36 NNLS runs.

## `Machine_Learning/`

- **`data/normalized_csv/`** — copy of V2 outputs: 36 mixture CSVs and 202 reference CSVs, plus the Excel workbook.
- **`scripts/`** — legacy/table-building scripts. They extract information (`extraction_data.py`), assemble spectra with concentrations (`assemble_spectral_dataset.py`, `build_ml_dataset.py`), create reference and mixture matrices (`create_reference_*`, `create_mixtures_*`), augment spectra (`aug.py`), plot references, and include an early `training_pls.py`.
- **`results/`** — intermediate tables produced by those scripts:
  - `reference_standard.csv`, `reference_pure_shift.csv`, `ml_dataset_standard.csv`, `ml_dataset_pure_shift.csv`
  - `mixture_formatted_standard.csv`, `mixture_formatted_pure_shift.csv`
  - `artificial_mixtures*.csv`, `assembled_spectra_with_concentrations.csv`, `final_concentration_table.csv`, `table_s1_m1.csv`, etc.
- **`new_scripts/`** — current model pipeline:
  - `aug_conc4.py` — generate artificial mixtures from references with realistic noise/variation.
  - `normalize.py` — normalize real mixture spectra by the 0 ppm reference region.
  - `pls_n1.py` — train/evaluate PLS with cross-validation, void-region masking, component selection.
  - `dnn.py` — train dense neural network (`dense_nmr_model.keras`, bundle `.joblib`), output history/predictions/plots.
  - `predict.py` / `predict_dnn.py` — apply trained PLS/DNN models to normalized real mixture spectra.
  - Matching `.sh` scripts show the exact commands.
- **Experiment folders** (naming explained in `read me _).pdf`):
  - `new_results_Std`, `new_results_PS` — baseline results for standard and pure shift models.
  - Noise variants: `no_noise` = noise ÷ 2, `high_noise` = noise × 2.
  - Threshold variants: `d2` = threshold × 2? The readme says threshold doubled then divided by 2; `x2`/`d2` folders cover both. Combined folders like `PS_high_noise_threshold_d2` combine noise and threshold settings.
  - Each folder contains: `generated.csv` (10,000 augmented mixtures), `aug3.sh`, model files (`pls_nmr_model_WITH_MASK.joblib`, `dense_nmr_model.keras`, `dense_nmr_bundle.joblib`), predictions (`pls_predictions.csv`, `dense_predictions_real_spectra.csv`, `predicted_concentrations*.csv`), normalization summaries, kept-ppm-region tables, training history, and regression/CV/loss plots.

## How the pieces fit together

```
Raw JCAMP-DX spectra + Excel concentration workbook
        │
        ├──► Calibration_pipeline
        │      reference spectra → integrate peaks → calibration curves and
        │      all_compounds_*_calibration_parameters.csv
        │
        ├──► V2_RMN_pipeline
        │      mixture + reference spectra → TSP-normalized full spectra
        │      → plots_full/ and normalized_csv/
        │
        ├──► Machine_Learning
        │      normalized_csv → dataset tables (results/)
        │      → aug_conc4.py (10,000 artificial mixtures)
        │      → PLS + DNN training → model files
        │      → prediction on real mixtures → predictions/plots
        │
        └──► Evaluation_pipeline.zip
               real mixture spectra + calibration parameters/reference library
               → integral-based quantification and NNLS deconvolution
               → concentration matrices and comparison against expectations
```

Nothing was modified, moved, or deleted.
