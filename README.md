# CSPR: SRLG-Aware Network Survivability Routing

An experimental Python project for evaluating network survivability routing under SRLG (Shared Risk Link Group) failures, with additional incremental recovery simulation and result analysis utilities.

## Highlights

- Implements an SRLG-oriented recovery workflow with a **Cross-SRLG Reuse** strategy.
- Supports **batch evaluation** across multiple predefined network datasets.
- Provides post-run analysis for success rate, performance, and path quality metrics.
- Includes an **incremental recovery simulation** module for dynamic failure/resource-change scenarios.
- Can optionally export network topology visualizations.

## Project Structure

```text
CSPR/
├── main.py                         # Main entry: batch algorithm execution + comparison analysis
├── incremental_recovery_example.py # Incremental recovery experiments
├── result_analysis.py              # Detailed analysis on result/performance files
├── result_group_analysis.py        # Group-level result aggregation
├── result_output.py                # Result generation/output helper script
├── src/
│   └── core/
│       ├── survivability.py
│       ├── incremental_recovery.py
│       ├── network.py
│       ├── service.py
│       ├── path.py
│       └── bandwidth.py
└── 大网生存性路由算法数据集/            # Input datasets (edges/services + baseline outputs)
```

## Requirements

- Python 3.9+ (recommended)
- Core: standard library only + `tqdm`
- Optional (for plotting/visualization): `matplotlib`, `networkx`, `numpy`

Install dependencies:

```bash
pip install tqdm matplotlib networkx numpy
```

## Dataset Format

Each dataset is expected under:

`大网生存性路由算法数据集/<network_name>/`

Minimum required files:

- `edges.csv`
- `services.csv`

For baseline comparison in analysis, the dataset folder is also expected to include:

- `result_1.csv`
- `perfStatis_1.csv`

## Quick Start

### 1) Run batch survivability routing

```bash
python main.py
```

This script will guide you interactively to:

- choose one or more networks
- choose algorithm(s)
- decide whether to generate topology visualization
- run routing + result analysis

### 2) Run incremental recovery simulation

```bash
python incremental_recovery_example.py
```

This script supports:

- selecting one or multiple networks
- selecting recovery modes (cache-enabled migration / real-time cache / full recompute)
- selecting event scenarios (link failure, bandwidth decrease, bandwidth increase)
- selecting SRLG test groups (manual/random/all/multi-group)

## Output Layout

Primary outputs are written to:

- `results/result/<network_name>/`
  - `result_cross_srlg_reuse.csv`
  - `perfStatis_cross_srlg_reuse.csv`
  - `timeStatis_cross_srlg_reuse.txt`
  - `failureAnalysis_cross_srlg_reuse.txt`
  - `comparison_<network_name>_cross_srlg_reuse.txt`
  - optional: `network_topology_<network_name>.png`

Incremental recovery outputs are written to:

- `results/incremental_recovery/`
  - scenario summary CSV files
  - optional distribution plots (`*_retrieval_time.png`, `*_path_search.png`)

## Notes

- Some paths are currently hard-coded to the Chinese dataset directory name (`大网生存性路由算法数据集`). Keep this folder name unchanged unless you update paths in scripts.
- The incremental recovery script expects prior routing outputs to exist before running full experiments.
- On a fresh run, make sure the input dataset folders contain complete CSV files.

## Reproducibility Tips

- Use a clean Python virtual environment.
- Keep dataset files versioned and immutable across experiments.
- Record Python/package versions together with generated result files.
