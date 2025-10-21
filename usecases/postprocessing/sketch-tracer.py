#%%
import pandas as pd
import random
import matplotlib.pyplot as plt
from utils import load_traces, mysavefig
import platform
import os
import sys
import argparse
from utils import label_anomalous_samples

"""
    Reads outcome of detector classifications and samples traces accordingly.
    It produces a CSV file where we have different columns for different detectors,
    and binary values indicating if trace is collected or not.

    ## Inputs

    Expects a results folder named "results" with subfolders for each detector, each containing:
    - uview_AD_<detector>.csv: aggregated classification results for the detector
    For example uview_AD_fdsketch.csv for FDSketch detector.

    If static configurations are not skipped (default), it also expects:
    - k*_l*_t*_eta*.csv files: static configuration classification results for FDSketch detector
    For example k30_l10_t99.9_eta0.csv for FDSketch with k=30, l=10, threshold=99.9, eta=0.


"""

def sketch_sample(LUT, x):
    """
    returns true if last sample processed by detector is classified anomalous
    """
    return LUT.truncate(after=x).tail(1).reset_index().loc[0,'predicted']


def parse_args():
    parser = argparse.ArgumentParser(description='Sample traces based on anomaly detector outputs')
    parser.add_argument('-e', '--id-exp', type=str, required=True, help='Experiment ID')
    parser.add_argument('-d', '--detectors', type=str, nargs='+', 
                       default=['fdsketch'],
                       help='List of detectors to use (e.g., fdsketch pca knn)')
    parser.add_argument('--skip-static', action='store_true',
                       help='Skip static FDSketch configurations (k*_l*_t*_eta*.csv files)')
    return parser.parse_args()


if __name__ == '__main__':
    args = parse_args()
    
    EXPERIMENT = args.id_exp
    basedir = os.getenv('DATASET_DIR', '/data/scratch/cornaca')
    detectors = args.detectors
    skip_static = args.skip_static
    
    savefig = True
    resdir = f'{basedir}/{EXPERIMENT}/results'
    include_head = False

    print(f"\n{'='*60}")
    print(f"| \033[1mTrace Sampling\033[0m | Experiment: {EXPERIMENT} |")
    print(f"{'='*60}")
    print(f"Detectors: {', '.join(detectors)}")
    if skip_static:
        print(f"Skip static configs: Yes")
    print(f"{'='*60}\n")

    # Build list of classification files to process
    sketch_classifications = []
    
    for detector in detectors:
        detector_dir = f'{resdir}/{detector.lower()}'
        
        if not os.path.exists(detector_dir):
            print(f"⚠️  Warning: Results directory not found for {detector}: {detector_dir}")
            continue
        
        # Add the aggregated uView file for this detector
        uview_file = f'uview_AD_{detector.lower()}.csv'
        if os.path.exists(os.path.join(detector_dir, uview_file)):
            sketch_classifications.append(f'{detector}/{uview_file}')
            print(f"✓ Found {uview_file} for {detector}")
        else:
            print(f"⚠️  Warning: {uview_file} not found for {detector}. Using best_config.csv if available.")
        
            # For backward compatibility: if detector is fdsketch, also include best_config.csv
            if detector.lower() in ['fdsketch', 'fdsketch_fast']:
                best_config_file = 'best_config.csv'
                if os.path.exists(os.path.join(detector_dir, best_config_file)):
                    sketch_classifications.append(f'{detector}/{best_config_file}')
                    print(f"✓ Found {best_config_file} for {detector} (backward compatibility)")
        
        # Include static configurations only if --skip-static is not set
        if not skip_static and detector.lower() in ['fdsketch', 'fdsketch_fast']:
            # Also include static configurations for FDSketch (k*_l*_t*_eta*.csv)
            static_configs = [f for f in os.listdir(detector_dir) 
                            if f.endswith('.csv') and f.startswith('k')]
            for config_file in static_configs:
                sketch_classifications.append(f'{detector}/{config_file}')
            if static_configs:
                print(f"✓ Found {len(static_configs)} static configurations for {detector}")
        elif skip_static and detector.lower() in ['fdsketch', 'fdsketch_fast']:
            print(f"⏭️  Skipping static configurations for {detector} (--skip-static enabled)")

    if len(sketch_classifications) == 0:
        print('❌ No classification files found for any detector')
        sys.exit(1)

    print(f"\n📊 Total classification files to process: {len(sketch_classifications)}\n")

    #
    # Read traces and sample them according to the LUT: i.e., if previous sample in LUT is anomalous, 
    # then sample trace, otherwise resort to head based sampling
    # Automatically detect frontend trace file
    traces_dir = f'{basedir}/{EXPERIMENT}/traces'
    frontend_files = [f for f in os.listdir(traces_dir) if 'frontend' in f.lower() and f.endswith('.csv.gz')]

    # Get the main frontend file (excluding sampling files)
    frontend_files = [f for f in frontend_files if 'sampl' not in f]

    if len(frontend_files) == 0:
        print(f"❌ No trace file detected, check inside {traces_dir} folder")
        sys.exit(1)

    # get frontend service name
    frontend = os.getenv('FRONTEND_SVC_NAME', 'frontend')
    print(f"Frontend service name: {frontend}")

    FILE = f'{basedir}/{EXPERIMENT}/traces/{frontend}.csv.gz'
    anomalies_path = f"{basedir}/{EXPERIMENT}/faults.csv"

    print(f'==> Reading traces from {FILE}')

    traces = load_traces(FILE)

    traces['startTime'] = pd.to_datetime(traces['startTime'], unit='us', utc=True).dt.tz_convert('Asia/Riyadh')
    traces['endTime'] = pd.to_datetime(traces['endTime'], unit='us', utc=True).dt.tz_convert('Asia/Riyadh')
    traces = traces.sort_values(by='startTime').set_index('startTime')

    print(f'==> Total number of traces: {len(traces)}')

    # creates a column 'label' which tells if trace has been collected during injected anomaly
    traces, anomalies = label_anomalous_samples(traces, anomalies_path)

    # print(traces.head())
    
    #%%
    flag = True
    sampled_columns = {}  # Dictionary to store sampled columns

    for skc in sketch_classifications:        
        
        # Full path to classification file
        classification_file = os.path.join(resdir, skc)
        
        if not os.path.exists(classification_file):
            print(f"⚠️  Skipping missing file: {classification_file}")
            continue
        
        LUT = pd.read_csv(
            classification_file, 
            parse_dates=['timestamp'], 
            usecols=['timestamp', 'predicted'],
            index_col='timestamp'
        )

        if flag:
            # do it only once
            flag = False
            LUT_s = LUT.index[0]
            LUT_e = LUT.index[-1]

            # Debug and some sanity check
            # print(f"LUT_s: {LUT_s}, type: {type(LUT_s)}")
            # print(f"LUT_e: {LUT_e}, type: {type(LUT_e)}")
            # print(f"Traces index min: {traces.index.min()}")
            # print(f"Traces index max: {traces.index.max()}")
            # print(f"Traces index timezone: {traces.index.tz}")
            # print(f"LUT index timezone: {LUT.index.tz}")
            
            # Check if there's any overlap between traces and LUT time ranges
            traces_start = traces.index.min()
            traces_end = traces.index.max()

            # Check for overlap
            if traces_end < LUT_s or traces_start > LUT_e:
                print(f"❌  ERROR: No overlap between traces ({traces_start} to {traces_end}) and LUT ({LUT_s} to {LUT_e})")
                print("This will result in an empty dataframe. Check your data sources.")
                sys.exit(1)

            traces = traces[LUT_s:LUT_e]
            print(f'==> {len(traces)} traces in the test, start time: {LUT_s}, end time: {LUT_e}')

        # Create column name from detector and configuration
        col = skc.replace('/', '_').replace('.csv', '')
        if 'uview' in col:
            # then just use detector name
            col = col.split('_')[0]
        else:
            # just use the configuration part
            col = '_'.join(col.split('_')[1:])
        
        sampled_columns[col] = traces.apply(lambda x: sketch_sample(LUT, x.name), axis=1)
        print(f"✓ Added sampled traces for: {col}")

    # Concatenate all sampled columns at once
    traces = pd.concat([traces, pd.DataFrame(sampled_columns)], axis=1)

    #  we add all traces sampled for different head sampling percentages
    percentage = [1, 5, 10, 20]
    for p in percentage:
        try:
            print(f'==> Reading head sampled traces with percentage {p:.1f}x')
            # read head sampled traces with percentage p
            headdf = load_traces(
                f'{basedir}/{EXPERIMENT}/traces/{frontend}_sampling_{p:.1f}x.csv.gz', 
            )
        except FileNotFoundError:
            print(f'File not found: {basedir}/{EXPERIMENT}/traces/{frontend}_sampling_{p:.1f}x.csv.gz. Skipping...')
            continue

        headdf['startTime'] = pd.to_datetime(headdf['startTime'], unit='us', utc=True).dt.tz_convert('Asia/Riyadh')
        headdf.set_index('startTime', inplace=True)
        headdf[f'head_{p}'] = 1
        # sort values by index, keep only those in LUT interval
        headdf = headdf.sort_values(by='startTime')[LUT_s:LUT_e]

        # join head sampled traces with detector sampled traces
        # we use outer join to keep all traces in detectors, and then fill NaN with
        # zeros to account for those not present in head sampling file
        traces = headdf[[f'head_{p}']].join(
            traces, 
            how='outer').fillna(0)
        # convert index to tz Asia/Riyadh
        traces.index = traces.index.tz_convert('Asia/Riyadh')

    print(f'\n==> Final sampled traces:')
    print(traces.head())
    print(f'\nColumns: {list(traces.columns)}')
    
    # save to CSV
    output_file = f'{basedir}/{EXPERIMENT}/traces/{frontend}_detector_sampled.csv.gz'
    print(f'\n==> Saving sampled traces to {output_file}')
    traces.to_csv(output_file, compression='gzip')
    
    print(f'\n{"="*60}')
    print(f'✅ Trace sampling completed successfully!')
    print(f'{"="*60}\n')