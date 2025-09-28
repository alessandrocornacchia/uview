#%%
import os
import pandas as pd
import matplotlib.pyplot as plt
from utils import label_anomalous_samples, mysavefig
import sklearn
import platform
import itertools
import sys
import argparse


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
    
    parser.add_argument("--id-exp", "-e", type=str, help="Experiment ID", required=False)
    parser.add_argument('--ks', type=str, required=True,
                       help='Comma-separated list of k values (e.g., "5,6,7,8,10,15,20,30")')
    parser.add_argument('--ls', type=str, required=True,
                       help='Comma-separated list of l values (e.g., "25,50")')
    parser.add_argument('--ths', type=str, required=True,
                       help='Comma-separated list of threshold values (e.g., "99,99.9")')
    parser.add_argument('--etas', type=str, required=True,
                       help='Comma-separated list of eta values (e.g., "0,0.01,0.1")')
    
    return parser.parse_args()
    


def aggregate_classifications(files):
    """
    Logical OR of the output of all sketches:
    if at least one sketch detects an anomaly, the sample is labeled as anomalous
    """
    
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
            
            print('✅' + configlabel + f'. Used {len(files)} sketches/services in the classification')
            break
        except FileNotFoundError:
            pass
    
    # no valid configuration found, there is nothing to aggregate
    if i+1 == len(files):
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

print(f'==> Reading from {basedir}/{EXPERIMENT_ID}')

anomalies_path = f"{basedir}/{EXPERIMENT_ID}/faults.csv"

# Parse command line arguments for hyperparameters
ks = parse_list_arg(args.ks)
ls = parse_list_arg(args.ls)
ths = parse_list_arg(args.ths)
etas = parse_list_arg(args.etas)


saveplot = True
directory = f'{basedir}/{EXPERIMENT_ID}/results/'
service_dirs = [x for x in os.listdir(directory) if os.path.isdir(os.path.join(directory, x))]

header = ['k','l','th','eta','f1','precision','recall','fpr']

# this file will contain the classification performance for various sketch sizes
NON_TUNED_HYPERPARAMETER_FILENAME = "performance.csv"
# here we store the best configuration per service (i.e., after hypertuning step)
TUNED_HYPERPARAMETER_FILENAME = "best_config_parameters_and_performance.csv"

# Uncomment below only for gridsearch.py (see below - unused now)
# with open(directory + f'/{NON_TUNED_HYPERPARAMETER_FILENAME}', 'w') as f:
#         f.write(','.join(header) + '\n')

"""
Here we compute the performance when all sketches use the same hyperparameters, i.e., no tuning per service
"""
for k,l,th,eta in itertools.product(ks,ls,ths,etas):
    
    configlabel = f'k{k}_l{l}_t{th:.1f}_eta{float(eta)}'
    files = [f'{directory}{svc}/{configlabel}/classification.csv' for svc in service_dirs]
    
    df = aggregate_classifications(files)

    # Uncomment below only for gridsearch.py (essentially would yield the drop in performance when merging sketches
    # because the side-effect can be increased false positives when no anomalies are present)

    # if df is not None:  # for non valid combinations of parameters it might return none
        
    #     df.to_csv(directory + f'{configlabel}.csv')
        
    #     df['label'] = df['label'].astype(bool)
    #     df['predicted'] = df['predicted'].astype(bool)

    #     f1 = sklearn.metrics.f1_score(df.label.values, df.predicted.values)
    #     precision = sklearn.metrics.precision_score(df.label.values, df.predicted.values)
    #     recall = sklearn.metrics.recall_score(df.label.values, df.predicted.values)

    #     cm = sklearn.metrics.confusion_matrix(df.label.values, df.predicted.values)
        
    #     # Handle cases where confusion matrix might not be 2x2
    #     if cm.shape == (2, 2):
    #         tn, fp, fn, tp = cm.ravel()
    #     elif cm.shape == (1, 1):
    #         # Only one class present in the data
    #         if df.label.values[0] == 0:  # Only negative class
    #             tn = cm[0, 0]
    #             fp = fn = tp = 0
    #         else:  # Only positive class
    #             tp = cm[0, 0]
    #             tn = fp = fn = 0
    #     else:
    #         print(f"Unexpected confusion matrix shape: {cm.shape}")
    #         continue

    #     fpr = fp / (fp + tn) if (fp + tn) > 0 else 0

    #     # append to csv all performance metrics
    #     with open(directory + f'/{NON_TUNED_HYPERPARAMETER_FILENAME}', 'a') as f:
    #         f.write(f'{k},{l},{th:.1f},{eta},{f1},{precision},{recall},{fpr}\n')
        

# Aggregate sketches using best configuration for each service
try:
    best_config = pd.read_csv(directory + f'/{TUNED_HYPERPARAMETER_FILENAME}')
except FileNotFoundError:
    print(f'Error: {directory + f"/{TUNED_HYPERPARAMETER_FILENAME}"} not found. It must be exported by eval-predictions.py. Run hyperparameter tuning first')
    sys.exit(1)

configs = best_config.apply(
    lambda x: f'{x["service"]}/k{x["k"]}_l{x["l"]}_t{x["threshold"]:.1f}_eta{float(x["eta"])}', 
    axis=1
)
files = [f'{directory}{c}/classification.csv' for c in configs]
df = aggregate_classifications(files)
df.to_csv(directory + f'best_config.csv')