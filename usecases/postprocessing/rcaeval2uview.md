# Postprocessing Tools

This directory contains tools for postprocessing experimental data.

## decompose_metrics.py

A script to decompose mixed metrics.csv files into per-service CSV files.

### Purpose

The RCAEval dataset contains `metrics.csv` files where all microservice metrics are mixed in a single file, with columns prefixed by service names (e.g., `adservice_container-cpu-system-seconds-total`). This script splits these files into separate `data.csv` files for each service, creating a directory structure similar to the adaptive-sampling artifacts.

### Input Structure
```
~/RCAEval/data/RE2/RE2-OB/<service>_<failure>/<run_id>/metrics.csv
```

### Output Structure
```
~/RCAEval/data_per_service/RE2/RE2-OB/<service>_<failure>/<run_id>/metrics/<service_name>/data.csv
```

### Usage

#### Process entire directory tree
```bash
python3 decompose_metrics.py ~/RCAEval/data/RE2/RE2-OB ~/RCAEval/data_per_service/RE2/RE2-OB
```

#### Process specific failure case
```bash
python3 decompose_metrics.py \
  ~/RCAEval/data/RE2/RE2-OB/checkoutservice_mem \
  ~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_mem
```

#### Process single metrics file
```bash
python3 decompose_metrics.py \
  -f ~/RCAEval/data/RE2/RE2-OB/checkoutservice_mem/2/metrics.csv \
  -o ~/RCAEval/data_per_service/RE2/RE2-OB/checkoutservice_mem/2/metrics
```

#### Verbose output
Add `-v` or `--verbose` flag to see detailed progress:
```bash
python3 decompose_metrics.py ~/RCAEval/data/RE2/RE2-OB ~/RCAEval/data_per_service/RE2/RE2-OB -v
```

### How It Works

1. **Service Extraction**: The script identifies service names by looking at the prefix before the first underscore in each column name.

2. **Grouping**: Columns are grouped by their service name (e.g., all columns starting with `adservice_` are grouped together).

3. **Splitting**: For each service, a new DataFrame is created containing:
   - The `time` column (shared across all services)
   - All columns belonging to that service

4. **Output**: Each service's data is written to `<service_name>/data.csv` in the output directory.

### Example

Given an input file with columns:
```
time, adservice_container-cpu-system-seconds-total, checkoutservice_container-cpu-system-seconds-total, ...
```

The script creates:
- `adservice/data.csv` with columns: `time, adservice_container-cpu-system-seconds-total, ...`
- `checkoutservice/data.csv` with columns: `time, checkoutservice_container-cpu-system-seconds-total, ...`
- etc.

### Requirements

- Python 3.6+
- pandas
- tqdm (optional, for progress bars)

### Notes

- The script automatically creates all necessary directories
- Existing files will be overwritten
- The `time` column is included in all service-specific files
- Service names are case-sensitive
