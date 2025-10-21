# This script reads a dataset from a csv file and splits it into a training and test set to be input to uView
#%%
import pandas as pd
import os
import argparse
import sys
# Add the path to import utils
sys.path.append('/home/cornaca/uview/usecases')
from postprocessing.utils import label_anomalous_samples
from postprocessing.normalizers import SifterSampler

parser = argparse.ArgumentParser()
parser.add_argument("--id-exp", "-e", type=str, help="Experiment ID", required=False)
args = parser.parse_args()

experiment_id = args.id_exp

# get folders in directory ../datasets/metrics/202409091926-202409091958/
datasetdir = os.environ.get('DATASET_DIR', './datasets')
timezone = os.environ.get('UTC_OFFSET_ZONE', 'Asia/Riyadh')

service_folders = [os.path.join(f'{datasetdir}/{experiment_id}/metrics', f) 
           for f in os.listdir(f'{datasetdir}/{experiment_id}/metrics') 
           if os.path.isdir(os.path.join(f'{datasetdir}/{experiment_id}/metrics', f))]


# fault-free
train_start_time = os.environ.get('EXPERIMENT_START_TS', '2024-09-09 19:26:00')
train_end_time = os.environ.get('START_INJECT_TS', '2024-09-09 19:40:00')

# validation daataset (with anomalies)
validation_start_time = os.environ.get('START_INJECT_TS', '2024-09-09 19:40:00')
validation_end_time = os.environ.get('N_ANOMALIES_TS', '2024-09-09 19:58:00')

test_start_time = os.environ.get('N_ANOMALIES_TS', '2024-09-09 19:40:00')
test_end_time = os.environ.get('END_INJECT_TS', '2024-09-09 19:58:00')

print(f'\n{"="*80}')
print(f'Experiment ID: {experiment_id}')
print(f'{"="*80}')
print(f'Train period:      {train_start_time} → {train_end_time}')
print(f'Validation period: {validation_start_time} → {validation_end_time}')
print(f'Test period:       {test_start_time} → {test_end_time}')
print(f'{"="*80}\n')

# split file faults.csv into validation and test faults.csv
if os.path.exists(f'{datasetdir}/{experiment_id}/faults.csv'):
    df_faults = pd.read_csv(f'{datasetdir}/{experiment_id}/faults.csv', parse_dates=['start', 'end'])
    df_faults_validation = df_faults[(df_faults['start'] >= validation_start_time) & (df_faults['end'] <= validation_end_time)]
    df_faults_test = df_faults[(df_faults['start'] >= test_start_time) & (df_faults['end'] <= test_end_time)]
    
    df_faults_validation.to_csv(f'{datasetdir}/{experiment_id}/faults_val.csv', index=False)
    n_faults_in_val = len(df_faults_validation["start"].unique())
    print(f'✓ Created validation faults_val.csv,  wrote {n_faults_in_val} fault injections rounds.\n')

# Collect statistics for summary table
summary_data = []

#%% split metrics datasets into train and test sets
for f in service_folders:
    service_name = os.path.basename(f)
    
    try:
        df = pd.read_csv(f'{f}/data.csv', parse_dates=['timestamp'], index_col='timestamp')
    except FileNotFoundError:
        print(f'⚠ Warning: {f}/data.csv not found, skipping...')
        continue
    
    # convert timestamp to desired timezone
    df.index = df.index.tz_convert(timezone)
    
    # Use .copy() to create explicit copies instead of views
    df_train = df.loc[train_start_time:train_end_time].copy()
    df_val = df.loc[validation_start_time:validation_end_time].copy()
    df_test = df.loc[test_start_time:test_end_time].copy()

    # sanity check
    assert len(df_train) > 0, f"Train set is empty for {service_name}"
    assert len(df_test) > 0, f"Test set is empty for {service_name}"

    # write to train and test files
    df_train.to_csv(f'{f}/data_train.csv')
    df_test.to_csv(f'{f}/data_test.csv')
    if len(df_val):
        df_val.to_csv(f'{f}/data_validation.csv')

    # Label test and validation sets with anomalies
    anomalies_path = f"{datasetdir}/{experiment_id}/faults.csv"
    
    # Label test set
    df_test_labeled, _ = label_anomalous_samples(df_test, anomalies_path, service_name)
    num_anomalous_test = len(df_test_labeled[df_test_labeled['label'] == 1])
    
    labeled_test_file = f'{f}/data_test_labeled.csv'
    try:
        df_test_labeled.to_csv(labeled_test_file)
    except Exception as e:
        print(f"❌ Error writing labeled test file for {service_name}: {e}")
        raise
    
    # Label validation set if it exists
    num_anomalous_val = 0
    if len(df_val):
        df_val_labeled, _ = label_anomalous_samples(df_val, anomalies_path, service_name)
        num_anomalous_val = len(df_val_labeled[df_val_labeled['label'] == 1])
        
        labeled_val_file = f'{f}/data_validation_labeled.csv'
        try:
            df_val_labeled.to_csv(labeled_val_file)
        except Exception as e:
            print(f"❌ Error writing labeled validation file for {service_name}: {e}")
            raise

    # copy column_desc.json file to column_desc_train.json and column_desc_test.json
    os.system(f'cp {f}/column_desc.json {f}/column_desc_train.json')
    os.system(f'cp {f}/column_desc.json {f}/column_desc_test.json')
    
    # Collect statistics
    summary_data.append({
        'Service': service_name,
        'Train': len(df_train),
        'Validation': len(df_val),
        'Test': len(df_test),
        'Val Anomalies': num_anomalous_val,
        'Test Anomalies': num_anomalous_test
    })

# Print summary table
print(f'\n{"="*80}')
print(f'DATASET SPLIT SUMMARY')
print(f'{"="*80}')
summary_df = pd.DataFrame(summary_data)
print(summary_df.to_string(index=False))
print(f'{"="*80}')
print(f'Total services processed: {len(summary_data)}')
print(f'Total anomalous samples (validation): {summary_df["Val Anomalies"].sum()}')
print(f'Total anomalous samples (test): {summary_df["Test Anomalies"].sum()}')
print(f'{"="*80}\n')

