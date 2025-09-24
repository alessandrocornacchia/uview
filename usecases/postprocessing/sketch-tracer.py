#%%
import pandas as pd
import random
import matplotlib.pyplot as plt
from utils import load_traces, mysavefig
import platform
import os
import sys
from utils import label_anomalous_samples
from globals import *

"""
    Reads outcome of sketch classifications and samples traces accordingly.
    It produces a CSV files where we have different columns for different sketch 
    parameters, and binary values indicating if trace is collected or not.
"""

def sketch_sample(LUT, x):
    """
    returns true if last sample processed by PodSketch is classified anomalous
    """
    return LUT.truncate(after=x).tail(1).reset_index().loc[0,'predicted']


savefig = True

resdir = f'{basedir}/{DATASET_TIMEFRAME}/results'
include_head = False


# print('')
# print('=============================')
# print(f"Detector (env variable ALGORITHM): {os.environ.get('ALGORITHM').lower()}")
# print('=============================')
# print('')

# if os.environ.get("ALGORITHM").lower() == "fdsketch":
#     sketch_classifications = [csv for csv in os.listdir(resdir) if csv.endswith('.csv') and csv.startswith('k')]
# else:
#     sketch_classifications = []


# files containing metrics classification results for the different sketches
sketch_classifications = [csv for csv in os.listdir(resdir) if csv.endswith('.csv') and csv.startswith('k')]
sketch_classifications.append('best_config.csv')

#
# Read traces and sample them according to the LUT: i.e., if previous sample in LUT is anomalous, 
# then sample trace, otherwise resort to head based sampling
# Automatically detect frontend trace file
traces_dir = f'{basedir}/{DATASET_TIMEFRAME}/traces'
frontend_files = [f for f in os.listdir(traces_dir) if 'frontend' in f.lower() and f.endswith('.csv.gz')]


# Get the main frontend file (excluding sampling files)
frontend_files = [f for f in frontend_files if 'sampl' not in f]

if len(frontend_files) == 0:
    print(f"❌ No trace file detected, check inside {traces_dir} folder")
    sys.exit(1)

# get frontend service name
frontend = os.getenv('FRONTEND_SVC_NAME', 'frontend')
print(f"Frontend service name: {frontend}")



FILE = f'{basedir}/{DATASET_TIMEFRAME}/traces/{frontend}.csv.gz'
anomalies_path = f"{basedir}/{DATASET_TIMEFRAME}/faults.csv"

print(f'==> Reading traces from {FILE}')

traces = load_traces(FILE)

traces['startTime'] = pd.to_datetime(traces['startTime'], unit='us', utc=True).dt.tz_convert('Asia/Riyadh')
traces['endTime'] = pd.to_datetime(traces['endTime'], unit='us', utc=True).dt.tz_convert('Asia/Riyadh')
traces = traces.sort_values(by='startTime').set_index('startTime')

print(f'==> Total number of traces: {len(traces)}')

# creates a column 'label' which tells if trace has been collected during injectd anomaly
traces, anomalies = label_anomalous_samples(traces, anomalies_path)


print(traces.head())
#%%
flag = True
if len(sketch_classifications) == 0:
    print('❌ Missing sketch classifications')
    sys.exit(0)

for skc in sketch_classifications:        
    
    LUT = pd.read_csv(
        os.path.join(resdir, skc), 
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
        print(f"LUT_s: {LUT_s}, type: {type(LUT_s)}")
        print(f"LUT_e: {LUT_e}, type: {type(LUT_e)}")
        print(f"Traces index min: {traces.index.min()}")
        print(f"Traces index max: {traces.index.max()}")
        print(f"Traces index timezone: {traces.index.tz}")
        print(f"LUT index timezone: {LUT.index.tz}")
        
        # Check if there's any overlap between traces and LUT time ranges
        traces_start = traces.index.min()
        traces_end = traces.index.max()

        # Check for overlap
        if traces_end < LUT_s or traces_start > LUT_e:
            print(f"❌  ERROR: No overlap between traces ({traces_start} to {traces_end}) and LUT ({LUT_s} to {LUT_e})")
            print("This will result in an empty dataframe. Check your data sources.")
            # You might want to exit here or handle this case differently
            sys.exit(1)

        traces = traces[LUT_s:LUT_e]
        print(f'==> Keeping only traces in the interval {LUT_s} - {LUT_e}')
        print('\n\n---------------------------------------')
        print(f'Traces head:')
        print(traces.head())
        print(f'Traces tail:')
        print(traces.tail())
        print('---------------------------------------\n\n')

    col = ''.join(skc.split('.')[:-1])
    traces[col] = traces.apply(lambda x: sketch_sample(LUT, x.name), axis=1)


#  we add all traces sampled for different head sampling percentages and we as well compute
# the union of sketch and head sampling
percentage = [1, 5, 10, 20]
for p in percentage:
    try:
        print(f'==> Reading head sampled traces with percentage {p:.1f}x')
        # read head sampled traces with percentage p
        headdf = load_traces(
            f'{basedir}/{DATASET_TIMEFRAME}/traces/{frontend}_sampling_{p:.1f}x.csv.gz', 
        )
    except FileNotFoundError:
        print(f'File not found: {basedir}/{DATASET_TIMEFRAME}/traces/{frontend}_sampling_{p:.1f}x.csv.gz. Skipping...')
        continue

    headdf['startTime'] = pd.to_datetime(headdf['startTime'], unit='us', utc=True).dt.tz_convert('Asia/Riyadh')
    headdf.set_index('startTime', inplace=True)
    headdf[f'head_{p}'] = 1
    # sort values by index, keep only those in LUT interval
    headdf = headdf.sort_values(by='startTime')[LUT_s:LUT_e]

    # join head sampled traces with sketch sampled traces
    # we use outer join to keep all traces in sketch, and then fill NaN with
    # zeros to account for those not present in head sampling file
    traces = headdf[[f'head_{p}']].join(
        traces, 
        how='outer').fillna(0)
    # convert index to tz Asia/Riyadh
    traces.index = traces.index.tz_convert('Asia/Riyadh')
    #traces[f'sketch+head_{p}'] = traces.apply(lambda x: max(x[f'head_{p}'], x['sketch']), axis=1)

print(f'==> Final sampled traces:')
print(traces.head())
# save to CSV
print(f'==> Saving sampled traces to {basedir}/{DATASET_TIMEFRAME}/traces/{frontend}_sketch_sampled.csv.gz')
traces.to_csv(
    f'{basedir}/{DATASET_TIMEFRAME}/traces/{frontend}_sketch_sampled.csv.gz',
    compression='gzip'
)