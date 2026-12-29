# Scripts README — NMR V2 pipeline (standalone Python)

This directory reproduces the `V2_RMN_pipeline` workflow without Snakemake. The
two numbered scripts are standalone Python runners that call `plot_new.py` once
per JCAMP-DX spectrum with the same flags, parameters, output paths, and log
files as the original Snakefile.

## Contents

| File | Role |
|---|---|
| `1_plot_full_mixture_spectrum.py` | Processes all mixture spectra in `data/*.dx` |
| `2_plot_full_reference_spectrum.py` | Processes all reference spectra in `data/metadata/*-Reference/*.dx` |
| `plot_new.py` | Unchanged copy of the V2 processing script; performs JCAMP-DX reading, TSP referencing, plotting, and normalized CSV export |
| `environment.yml` | Conda environment definition (`numpy>=2.0,<3`, matplotlib, scipy, pandas, scikit-learn, openpyxl, nmrglue) |
| `data/` | Input copies: 36 mixtures and 202 reference spectra |
| `results/` | Generated plots and normalized CSV files |
| `logs/` | One log file per processed spectrum |

## Environment setup

The pipeline requires Python 3.11 with NumPy ≥ 2.0 (the script uses
`np.trapezoid`, added in NumPy 2.0), NumPy-compatible matplotlib ≥ 3.9, scipy,
nmrglue, pandas, scikit-learn, and openpyxl.

Create the environment from `environment.yml`:

```bash
micromamba create -f environment.yml -p .venv
```

Or with conda:

```bash
conda env create -f environment.yml
```

Run the scripts with the environment's Python interpreter. The runners invoke
`plot_new.py` using `sys.executable` by default, so the same environment is
used for both the runner and the child process:

```bash
.venv/bin/python 1_plot_full_mixture_spectrum.py
.venv/bin/python 2_plot_full_reference_spectrum.py
```

Run the two scripts in order. Each script stops on the first failed spectrum
and returns the non-zero exit code from `plot_new.py`.

## Input data

Expected layout:

```text
data/
├── *.dx                              # 36 mixture spectra
└── metadata/
    └── <Compound>-Reference/
        └── *.dx                      # 202 reference spectra across 14 compounds
```

Files whose names start with `._` (macOS AppleDouble sidecars) are ignored,
matching the original Snakefile.

By default, input is read from `data/` next to the scripts. Override with:

```bash
V2_DATA_DIR=/path/to/data .venv/bin/python 1_plot_full_mixture_spectrum.py
```

To use a different Python interpreter for the child calls:

```bash
PYTHON_BIN=/path/to/python .venv/bin/python 1_plot_full_mixture_spectrum.py
```

## `1_plot_full_mixture_spectrum.py`

Processes every mixture spectrum matching `data/*.dx` (sorted, excluding
`._*`).

**Input:** each `data/<sample>.dx`

**Outputs per spectrum:**

- `results/plots_full/mixtures/<sample>.png`
- `results/normalized_csv/mixtures/<sample>.csv`
- `logs/plot_full_mixtures/<sample>.log`

**Command flags passed to `plot_new.py`** (identical to the Snakefile rule):

```text
--ppm
--auto-ref
--ref-guess -3.0
--ref-window 0.4
--ref-target 0.0
--peak-sign positive
--linewidth 0.8
--full-spectrum
--hide-negative-intensities
--tsp-integral-min -0.05
--tsp-integral-max 0.05
--normalized-csv <output csv>
--output <output png>
```

The script creates output and log directories automatically. It performs no
calibration integration; it only plots full spectra and exports TSP-normalized
CSVs.

## `2_plot_full_reference_spectrum.py`

Processes every reference spectrum under `data/metadata/*-Reference/*.dx`
(sorted, excluding `._*`).

**Input:** each `data/metadata/<Compound>-Reference/<sample>.dx`

**Outputs per spectrum:**

- `results/plots_full/references/<Compound>-Reference/<sample>.png`
- `results/normalized_csv/references/<Compound>-Reference/<sample>.csv`
- `logs/plot_full_references/<Compound>-Reference/<sample>.log`

It passes the same flag set and parameter values as script 1 to `plot_new.py`.

## Processing performed by `plot_new.py`

For each spectrum, `plot_new.py`:

1. Reads the JCAMP-DX file with `nmrglue`.
2. Builds the chemical-shift ppm axis.
3. Locates the TSP reference peak around `ref_guess = -3.0 ppm` inside a
   `0.4 ppm` window and shifts it to `0.0 ppm`.
4. Hides negative intensities.
5. Integrates the TSP region from `-0.05` to `0.05 ppm`.
6. Divides the full intensity array by the TSP integral.
7. Writes the normalized CSV with columns:
   `ppm, intensity, tsp_integral, intensity_divided_by_tsp_integral`.
8. Saves the full-spectrum PNG at 300 dpi.

## Expected results and checks

A complete run produces:

- 36 mixture PNGs and 36 mixture CSVs
- 202 reference PNGs and 202 reference CSVs
- 238 log files
- 0 log files containing `Traceback` or `Error`

The normalized CSVs are expected to be byte-identical to the original V2
pipeline results. PNG files are visually equivalent; their exact pixel
dimensions can differ because the updated environment uses a newer matplotlib
version than the one that originally produced the archived PNGs.

Useful verification commands:

```bash
ls results/plots_full/mixtures/*.png | wc -l          # 36
ls results/normalized_csv/mixtures/*.csv | wc -l      # 36
find results/plots_full/references -name '*.png' | wc -l    # 202
find results/normalized_csv/references -name '*.csv' | wc -l # 202
find logs -name '*.log' | wc -l                        # 238
grep -rlE 'Traceback|Error' logs | wc -l               # 0
```

Approximate full-run time on this machine: about 4 minutes for all 238
spectra.
