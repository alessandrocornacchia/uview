"""
Merge calssifications from multiple sketches.

## Prerequisites
- Run hyperparameter tuning for each sketch (i.e., each service) using `eval-predictions.py` first
- `best_config_parameters_and_performance.csv` must in the results directory
- <service_name>/k{}/l{}/t{}/eta{}/classification.csv must exist for each service

## Description
This script merges the classification results from multiple sketches (each corresponding to a different service)
using a logical OR operation. If at least one sketch detects an anomaly for a given timestamp, the merged result
labels that timestamp as anomalous.

### Static configuration
It reads the classification results from multiple services, each with its own hyperparameter configuration,
and combines them into a single DataFrame. The merged results are then saved to a CSV file in the results directory.

### Optimized configuration
Uses best hyperparameters for each service as determined by a prior hyperparameter tuning step.

## Artifacts generated:
- results/best_config.csv: a csv file containing the merged classification results using the best configuration for each service

"""

#%%
import os
import pandas as pd
import matplotlib.pyplot as plt
from utils import label_anomalous_samples, mysavefig, build_configuration_string_fdsketch
import sklearn
import platform
import itertools
import sys
import argparse


# Import from eval-predictions.py utility to build configuration strings (used to locate classification files)
sys.path.append(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
from postprocessing.tuning import get_configuration_builder

def parse_list_arg(arg_string):
    """Parse a comma-separated string into a list of appropriate types"""
    if not arg_string:
        return []
    
    items = [item.strip() for item in arg_string.split(',')]
    parsed_items = []
    
    for item in items:
        try:
            # Try to convert to int first
            parsed_items.append(int(item))
        except ValueError:
            try:
                # Try to convert to float
                parsed_items.append(float(item))
            except ValueError:
                # Keep as string if neither int nor float
                parsed_items.append(item)
    
    return parsed_items

def parse_args():
    parser = argparse.ArgumentParser(description='Merge and evaluate sketch classifications with hyperparameter grid search')
    
    parser.add_argument("--id-exp", "-e", type=str, help="Experiment ID", required=True)
    parser.add_argument('-d', '--detector', type=str, default='fdsketch',
                       help='Detector type (fdsketch, vae, knn, pca, etc.)')
    parser.add_argument('--ks', type=str, required=False,
                       help='Comma-separated list of k values (e.g., "5,6,7,8,10,15,20,30") - Required for FDSketch')
    parser.add_argument('--ls', type=str, required=False,
                       help='Comma-separated list of l values (e.g., "25,50") - Required for FDSketch')
    parser.add_argument('--ths', type=str, required=False,
                       help='Comma-separated list of threshold values (e.g., "99,99.9") - Required for FDSketch')
    parser.add_argument('--etas', type=str, required=False,
                       help='Comma-separated list of eta values (e.g., "0,0.01,0.1") - Required for FDSketch')
    parser.add_argument('--windows', type=str, required=False,
                       help='Comma-separated list of window size values for adaptive score normalization (optional)',)
    
    args = parser.parse_args()
    
    # Validate FDSketch-specific arguments
    if args.detector.lower() in ['fdsketch', 'fdsketch_fast']:
        if not all([args.ks, args.ls, args.ths, args.etas]):
            parser.error("FDSketch detector requires --ks, --ls, --ths, and --etas arguments")
    
    return args
    


def aggregate_classifications(files):
    """
    Logical OR of the output of all sketches:
    if at least one sketch detects an anomaly, the sample is labeled as anomalous
    """
    
    df = None
    
    # initialize dataframe with the first valid configuration found
    for i in range(len(files)):
        try:
            df = pd.read_csv(files[i], parse_dates=['timestamp']).set_index('timestamp')
            service_name = files[i].split('/')[-3]
            
            if 'predicted' in df.columns:
                df.rename(columns={'predicted': f'predicted_{service_name}'}, inplace=True)
            if 'score' in df.columns:
                df.rename(columns={'score': f'score_{service_name}'}, inplace=True)
            if 'label' in df.columns:
                df.rename(columns={'label': f'label_{service_name}'}, inplace=True)
            
            break
        except FileNotFoundError:
            # because we call this function with all possible configurations
            # some configurations might not exist for some services (e.g., if l < k in FDSketch)
            pass
    
    # no valid configuration found, there is nothing to aggregate
    if df is None:
        return None
    
    # merge with all other configurations
    for classification_pod_i in files[i+1:]:
        service_name = classification_pod_i.split('/')[-3]
        try:
            df_temp = pd.read_csv(
                classification_pod_i, parse_dates=['timestamp']
            ).set_index('timestamp')
            if 'predicted' in df_temp.columns:
                df_temp.rename(columns={'predicted': f'predicted_{service_name}'}, inplace=True)
            if 'score' in df_temp.columns:
                df_temp.rename(columns={'score': f'score_{service_name}'}, inplace=True)
            if 'label' in df_temp.columns:
                df_temp.rename(columns={'label': f'label_{service_name}'}, inplace=True)

            # here we aggregate all sketches in one dataframe
            df = df.join(df_temp)
        except FileNotFoundError:
            print(f'Not using {classification_pod_i}')
            continue        

    # Merge sketches (OR between labels: anomaly if at least one micros is anomalous)
    df['label'] = df[[c for c in df.columns if 'label' in c]].max(axis=1)
    df['predicted'] = df[[c for c in df.columns if 'predicted' in c]].max(axis=1)
    df['score'] = df[[c for c in df.columns if 'score' in c]].max(axis=1)

    # Check for missing values
    assert df['label'].isna().sum() == 0, "There are missing values in the 'label' column"
    assert df['predicted'].isna().sum() == 0, "There are missing values in the 'predicted' column"


    # Check unique values
    if not set(df['label'].unique()).issubset({0, 1}):
        print(f"❌ The 'label' column contains values other than 0 and 1: {df['label'].unique()}")
        sys.exit(1)
    if not set(df['predicted'].unique()).issubset({0, 1}):
        print(f"❌ The 'predicted' column contains values other than 0 and 1: {df['predicted'].unique()}")
        sys.exit(1)

    return df





#### ------------------------------ MAIN ----------------------------------------
args = parse_args()

basedir = os.environ.get('DATASET_DIR', '/data/scratch/cornaca')
EXPERIMENT_ID = args.id_exp

anomalies_path = f"{basedir}/{EXPERIMENT_ID}/faults.csv"

# Determine detector type
is_fdsketch = args.detector.lower() in ['fdsketch', 'fdsketch_fast']

if is_fdsketch:
    # Parse command line arguments for FDSketch hyperparameters
    ks = parse_list_arg(args.ks)
    ls = parse_list_arg(args.ls)
    ths = parse_list_arg(args.ths)
    etas = parse_list_arg(args.etas)
    windows = parse_list_arg(args.windows)


saveplot = True
directory = f'{basedir}/{EXPERIMENT_ID}/results/{args.detector.lower()}/'
service_names = [x for x in os.listdir(directory) if os.path.isdir(os.path.join(directory, x))]

header = ['k','l','th','eta','f1','precision','recall','fpr']

# here we store the best configuration per service (i.e., after hypertuning step)
TUNED_HYPERPARAMETER_FILENAME = "best_config_parameters_and_performance.csv"

"""
1) Here we compute the performance when all sketches use the same hyperparameters, i.e., no tuning per service
This section only applies to FDSketch, otherwise the vectors of hyperparameters would be empty and the loop would not run
"""
if is_fdsketch:

    print(f"\n{'+'*60}")
    print(f"| \033[1muView-static-configs\033[0m | Detector {args.detector.upper()} | Experiment: {args.id_exp} |")
    print(f"{'+'*60}")

    for k,l,th,eta,w in itertools.product(ks,ls,ths,etas,windows):
        
        # configlabel = f'k{k}_l{l}_t{th:.1f}_eta{float(eta)}_ws{w}' #TODO
        configlabel = build_configuration_string_fdsketch({
            'k': k,
            'l': l,
            'threshold': th,
            'eta': float(eta),
            'window_size': w
        })
        files = [f'{directory}{svc}/{configlabel}/classification.csv' for svc in service_names]
        
        df = aggregate_classifications(files)

        # Uncomment below only for gridsearch.py (essentially would yield the drop in performance when merging sketches
        # because the side-effect can be increased false positives when no anomalies are present)

        if df is not None:  # for non valid combinations of parameters it might return none
            df.to_csv(directory + f'{configlabel}.csv')
            print(f'✅ Results to: {directory}{configlabel}.csv')
        

"""
2) Aggregate sketches/detectors using best configuration for each service
"""

print(f'\n{"="*60}')
print(f'| \033[1muView-opt-configs\033[0m | Using best configuration for each service |')
print(f'{"="*60}\n')

try:
    best_config = pd.read_csv(directory + f'/{TUNED_HYPERPARAMETER_FILENAME}')
except FileNotFoundError:
    print(f'Error: {directory + f"/{TUNED_HYPERPARAMETER_FILENAME}"} not found. It must be exported by eval-predictions.py. Run hyperparameter tuning first')
    sys.exit(1)

# depending on the detector type and its parameters, it may vary the way we build the configuration string
# used to locate the classification files in filesystem

config_builder = get_configuration_builder(args.detector)
best_config['config_str'] = best_config.apply(config_builder, axis=1)
configs = best_config.apply(
    lambda x: f'{x["service"]}/{x["config_str"]}',
    axis=1
)

# now locate the files and pass them to the aggregation function to output final uView classification
files = [f'{directory}{c}/classification.csv' for c in configs]
df = aggregate_classifications(files)

if df is not None:
    # Finally save uView classifications with detector-specific filename
    output_filename = f'uview_AD_{args.detector.lower()}.csv'
    df.to_csv(directory + output_filename)
    print(f'✅ Saved aggregated {args.detector.upper()} results to: {directory}{output_filename}')

    if is_fdsketch:
        
        # preserve backward compatibility
        output_filename = 'best_config.csv'
        df.to_csv(directory + output_filename)
        print(f'✅ Saved aggregated FDSketch results to: {directory}{output_filename}')
else:
    print("❌ No valid classification files found for best configurations.")


