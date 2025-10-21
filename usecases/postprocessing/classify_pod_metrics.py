#%%
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os
from timeit import default_timer as timer
# from classifiers_window import AnomalyClassifier
from classifiers import AnomalyClassifier
from normalizers import ZNormalizer, SifterSampler
from utils import plot_score_distribution, plot_precision_recall
from utils import label_anomalous_samples
from utils import col_name_to_metric
from utils import mysavefig
from utils import build_configuration_string_fdsketch
from fdsketch.frequentDirections import FastFrequentDirections, FrequentDirections
from sklearn.metrics import f1_score, precision_score, confusion_matrix, recall_score, accuracy_score
import argparse
import sys
import shutil
import matplotlib.dates as mdates
import random
import time

# Set random seed
seed = int(time.time())
np.random.seed(seed)
# print(f"Random seed set to: {seed}")

############ default args (overriden by cmd line)
SERVICE = 'redis-cart'
DATASET_TIMEFRAME = '202312041030-202312041100'
l = 25
k = 10
threshold_p = 50
eta = 0
save_to_disk = f'/data/scratch/cornaca/results'
workdir = "/data/scratch/cornaca/datasets/metrics"
debug=False
available_tasks = ['classify', 'dynamic_sampling', 'plot_metrics_hpa']
task = 'classify'
ids = [12]
############

#%% DO NOT EXECUTE IN INTERACTIVE MODE
if __name__ == "__main__":
    
    args = argparse.ArgumentParser()
    args.add_argument("--service", "-s", type=str, help="Service name", required=True)
    args.add_argument("--time", "-t", type=str, help="Timeframe", required=False)
    args.add_argument("-k", type=int, help="Sketch size", required=True)
    args.add_argument("-l", type=int, help="Number of components", required=True)
    args.add_argument("--threshold", "-th", type=float, help="Threshold for anomaly detection (as percentile)", default=99)
    args.add_argument("--dir", "-d", type=str, help="Working directory", default=".")
    args.add_argument("--learning-rate", type=float, default=0.1, help="Learning rate for sketch update")
    args.add_argument("--debug", action='store_true', help="Debug mode")
    args.add_argument("--task", type=str, default="classify", help=f"Available tasks: {available_tasks}")
    args.add_argument("--ids", type=int, nargs='+', help=f"IDs of metrics to plot, space separated. Valid only if task is plot_metrics")
    args.add_argument("--window-size", type=int, default=0, help="Window size for adaptive normalizations (Sifter or others)", required=True)

    args = args.parse_args()

    SERVICE = args.service
    DATASET_TIMEFRAME = args.time
    l = args.l
    k = args.k
    threshold_p = args.threshold
    basedir = args.dir
    workdir = os.path.join(args.dir, 'metrics')
    save_to_disk = os.path.join(args.dir, 'results', 'fdsketch')
    eta = args.learning_rate
    debug = args.debug
    task = args.task
    ids = args.ids

    # if window size 0 or negative disable sifter
    window_size = args.window_size if args.window_size > 0 else None

#%%
if save_to_disk is not None:
    # use configuration string to create directory
    directory = build_configuration_string_fdsketch({
        'k': k,
        'l': l,
        'threshold': threshold_p,
        'eta': eta,
        'window_size': window_size
    })
    directory = f'{save_to_disk}/{SERVICE}/{directory}'

    print('Writing results to: ', directory, '...')
    if not os.path.exists(directory):
        os.makedirs(directory)
    logf = open(f'{directory}/log.txt', 'w')
else:
    logf = sys.stdout

#%%---------------------------- experiments ----------------------------

# parameters
TRAIN_FILE = f'{workdir}/{SERVICE}/data_train.csv'
TEST_FILE = f"{workdir}/{SERVICE}/data_test_labeled.csv"
VALIDATION_FILE = f"{workdir}/{SERVICE}/data_validation_labeled.csv"

COL_DESC_FILE = os.path.dirname(TRAIN_FILE) + '/column_desc_test.json'
anomalies_path = f"{basedir}/faults.csv"
drop = False

# we normalize time series data (unless window_size is specified in which
# case we use adaptive normalization on anomaly scores as per Quo Vadis paper)
normalize_ts_data = True
# if args.window_size is not None:
#     normalize_ts_data = False

nc = 50

# load train dataset
df_train = pd.read_csv(TRAIN_FILE, index_col='timestamp', parse_dates=['timestamp'])

# load validation dataset if exists
df_validation = None
try:
    df_validation = pd.read_csv(VALIDATION_FILE, index_col='timestamp', parse_dates=['timestamp'])    
except FileNotFoundError:
    print(f'Validation file {VALIDATION_FILE} not found, skipping validation set', file=logf)

# load test dataset
df_test = pd.read_csv(TEST_FILE, index_col='timestamp', parse_dates=['timestamp'])

# get ground truth label for validation and test sets
y_truth_test = df_test['label'].astype(int)
y_truth_val = df_validation['label'].astype(int) if df_validation is not None else None

# drop column label from test and validation sets to avoid issues during classification
df_test.drop(['label'], axis=1, inplace=True)
if df_validation is not None:
    df_validation.drop(['label'], axis=1, inplace=True)


if drop:
    cols = ['value_74', 'value_36', 'value_35'] # container_last_seen, container_start_time
    #cols = df_train.columns.values[-nc:]
    #col_to_drop = random.sample(list(df_train.columns.values[37:]), nd) # 
    df_train = df_train.drop(pd.Series(cols, dtype=object).unique(), axis=1)
    df_test = df_test.drop(pd.Series(cols, dtype=object).unique(), axis = 1)
    with open(f'dropped_{nc}.txt', 'w') as f:
        for e in col_name_to_metric(cols, COL_DESC_FILE): 
            print(e, file=f)


# save copy before processing
df_test_original = df_test.copy()
# just get anomalies for plotting later
_, anomalies = label_anomalous_samples(df_test_original, anomalies_path, SERVICE)


# normalize data to zero mean and unit variance
if normalize_ts_data:
    
    # for metrics with zero variance, we add a small epsilon to avoid division by zero
    # another more risky choice would be to use 1 as a std value (which means no scaling for that metric)
    mu = df_train.mean()
    std = df_train.std()
    std.replace([0], 1, inplace=True)

    # apply normalization to train, validation and test sets
    df_train = ((df_train - mu)/ std).fillna(0)
    if df_validation is not None:
        df_validation = ((df_validation - mu)/ std).fillna(0)
    df_test = ((df_test - mu)/ std).fillna(0)


if y_truth_test.sum() == 0 and task != "dynamic_sampling":
    print("No anomalies found in the test set")

# classifier parameters
n = len(df_train)                 # stream size
m = len(df_train.columns)         # number of features
        
if k > l:
    logf.close()
    # delete artifacts directory and raise error
    shutil.rmtree(directory, ignore_errors=True)
    print(f"Skipping configuration, k={k} must be smaller than l={l}")
    sys.exit(1)
if l > m:
    logf.close()
    shutil.rmtree(directory, ignore_errors=True)
    print(f"Skipping configuration, l={l} must be smaller than number of feature m={m}")
    sys.exit(1)

#%%
   
# sketch based classifier
classifier = AnomalyClassifier(
            k,
            sketch=FrequentDirections,
            d=m,
            ell=l,
            )

print(f'Model fitting started with {n} training samples, k={k}, l={l}...', file=logf)
classifier.fit(df_train.to_numpy())


# obtain anomaly scores for training set and decide threshold
scores = []
feature_scores_train = []
for _, row in df_train.iterrows():
    (_, score, score_vec) = classifier.classify(row)

    scores.append(score)
    feature_scores_train.append(score_vec)


#  classification threshold
threshold = np.percentile(scores, threshold_p)
print(f'Classification threshold set to : {threshold}', file=logf)


##### VALIDATION SET #########

# freeze the classifier to avoid updates during validation
# import copy
# classifier_validation = copy.deepcopy(classifier)
classifier.toggle_freeze(freeze=True)

if df_validation is not None:
    validation_scores = []
    classes = []
    elapsed = []
    feature_scores = []
    for _, row in df_validation.iterrows():

        # Sanity check: NaN and inf values
        if np.isnan(row).any() or np.isinf(row).any():
            print(f"❌ {directory}, NaN or inf values found in row: {row.name}")
            continue

        start = timer()
        try:
            # Sanity: keep only first m feature (prevents error if we added other columns to the test set (e.g., labels) --
            (c, score, score_vec) = classifier.classify(row[:m], th=threshold, eta=eta)
        except Exception as e:
            print(f"❌ {directory}, error during classification:", e)
            raise e
        

        validation_scores.append(score)
        classes.append(c)
        feature_scores.append(score_vec)

    df_validation['score'] = validation_scores
    df_validation['predicted'] = classes
    # convert to int 0,1
    df_validation['predicted'] = df_validation['predicted'].astype(int)

classifier.toggle_freeze(freeze=False)

####### TEST SET ########
# Now we can classify dataset containing anomalies

sampler = None

if window_size:
    sampler = SifterSampler(window_size=args.window_size, alpha=0.01)
    print(f'Sampling test data with SifterSampler (window_size={args.window_size}):')

sampled_by_sifter = []
rhos = []
test_scores = []
classes = []
elapsed = []
feature_scores = []
for _, row in df_test.iterrows():

    # Sanity check: NaN and inf values
    if np.isnan(row).any() or np.isinf(row).any():
        print(f"❌ {directory}, NaN or inf values found in row: {row.name}")
        continue

    start = timer()
    try:
        # Sanity: keep only first m feature (prevents error if we added other columns to the test set (e.g., labels) --
        (c, score, score_vec) = classifier.classify(row[:m], th=threshold, eta=eta)
    except Exception as e:
        print(f"❌ {directory}, error during classification:", e)
        raise e
    
    end = timer()
    elapsed.append(end - start)
    
    if sampler:
        # this is if we use a sampler to enforce a sampling budget
        rho = sampler.sample(score)
        rhos.append(rho)
        
        # sample with probability rho
        if np.random.rand() < rho:
            sampled_by_sifter.append(1) # sampled
        else:
            sampled_by_sifter.append(0) # not sampled
        ###

    test_scores.append(score)
    classes.append(c)
    feature_scores.append(score_vec)

df_test['score'] = test_scores
df_test['predicted'] = classes
# convert to int 0,1
df_test['predicted'] = df_test['predicted'].astype(int)
df_test['label'] = y_truth_test

if sampler:
    df_test['sifter'] = sampled_by_sifter

# if save_to_disk is not None:
#     df_test[['label', 'predicted', 'score']].to_csv(f'{directory}/classification.csv')

    plt.plot(rhos)
    # plot red star if rho > 1
    plt.plot(np.where(np.array(rhos) > 1)[0], np.array(rhos)[np.array(rhos) > 1], 'r*')
    plt.savefig(f'{directory}/sampling_probabilities.png')

print('Average inference time: %f [ms]' % (np.mean(elapsed) * 1000), file=logf)

plot_score_distribution(
    {'key': 'training', 'values': scores}, 
    {'key': 'test', 'values': test_scores},
    f=directory + '/score_distribution' if save_to_disk is not None else None)


# plot anomaly score for each metric and global one

ascoredf = pd.DataFrame(feature_scores)

top10_metrics = pd.DataFrame(
    ascoredf.abs().max().sort_values(ascending=False).head(3), 
    columns=['score'])

top10_metrics['desc'] = col_name_to_metric(top10_metrics.index.values, COL_DESC_FILE)

#leg = ['kube_pod_status_phase', 'container_file_descriptors', 'container_sockets']
fig = plt.figure(figsize=(3,1.5), dpi=300)
ascoredf[top10_metrics.index.values].abs().plot.line(ax=fig.gca())
#plt.gca().get_legend().remove()
#plt.title('Top-10 absolute scores')
plt.legend()
#plt.legend(leg, ncol=3, bbox_to_anchor=(0.5, 1.), fontsize=6)
#plt.legend(ncol=5, loc='upper center', bbox_to_anchor=(0.5, -0.2))
# I want to reduce the number of datetime ticks on x axis, only 3

plt.ylabel('Anomaly score')
plt.xlabel('Time of Day')
plt.xlim(df_test.index[0], df_test.index[-1])

plt.show()
if save_to_disk is not None:
    mysavefig(f'{directory}/top_metrics', bbox_inches='tight', verbose=False)
    top10_metrics.to_csv(f'{directory}/top10_metrics.csv')
else:
    plt.show()


# Next derive metrics on validation datasets
plot_precision_recall(df_test.label.values, test_scores, f=directory + '/precision_recall' if save_to_disk is not None else None)

#%%
# plot scores over time
#plt.figure()
ax = df_test[df_test['score'] > threshold].plot.line(
    y='score', 
    style='*', 
    color='r',
    label='Anomalous')
df_test.plot.line(
    y='score', 
    ax=ax,
    label='Not anomalous')
for a in anomalies:
    plt.axvspan(a[0], a[1], facecolor='r', alpha=0.3)
#myFmt = mdates.DateFormatter('%H:%M')
#plt.gca().xaxis.set_major_formatter(myFmt)
plt.legend(loc='lower right')
plt.xlim(df_test.index[0], df_test.index[-1])
plt.ylabel('Anomaly Score')
# plt.yscale('log')
plt.title(f'k={k},l={l},\\eta={eta},thresh={threshold:.10f}')
if save_to_disk is not None:
    mysavefig(f'{directory}/scores', bbox_inches='tight', verbose=False)
else:
    plt.show()

# plot also training scores over time
tmp = pd.DataFrame({'score': scores}, index=df_train.index)
print(tmp.head())
ax = tmp.plot.line(
    y='score',
    label='Train',)
df_validation.plot.line(
    y='score', 
    color='orange',
    ax=ax,
    label='Validation')
# myFmt = mdates.DateFormatter('%H:%M')
# plt.gca().xaxis.set_major_formatter(myFmt)
# plt.xlim(df_train.index[0], df_train.index[-1])
plt.ylabel('Anomaly Score')
plt.title(f'Training scores k={k},l={l},\\eta={eta}')
if save_to_disk is not None:
    mysavefig(f'{directory}/scores_train', bbox_inches='tight', verbose=False)
else:
    plt.show()

# plot anomaly score of a specifc metric over time
metric_id = 41
ascoredf.plot.line(
    y=f'value_{metric_id}',
    title=f'Anomaly score for metric ID {metric_id}',
    ylabel='Anomaly Score',
    xlabel='Time of Day',
    figsize=(5,2.5))
if save_to_disk is not None:
    mysavefig(f'{directory}/score_metric_{metric_id}', bbox_inches='tight', verbose=False)
else:
    plt.show()

#%% store accuracy metrics
f1 = f1_score(df_test.label.values, df_test.predicted.values)
precision = precision_score(df_test.label.values, df_test.predicted.values)
recall = recall_score(df_test.label.values, df_test.predicted.values, zero_division=np.nan)
accuracy = accuracy_score(df_test.label.values, df_test.predicted.values)
tn, fp, fn, tp = confusion_matrix(df_test.label.values, df_test.predicted.values, labels=[0, 1]).ravel()
fpr = fp / (fp + tn)

HEADER = 'k,l,threshold,eta,window_size,service,f1,precision,recall,accuracy,fpr'
row = [
        k,
        l,
        threshold_p,
        eta,
        args.window_size if args.window_size is not None else '',
        SERVICE,
        f1,
        precision,
        recall,
        accuracy,
        fpr
]



with open(f'{directory}/results.csv', 'w') as fres:
    print(HEADER, file=fres)
    print(','.join([str(x) for x in row]),file=fres)


if df_validation is not None:
    
    df_validation['label'] = y_truth_val.astype(int)

    f1 = f1_score(df_validation.label.values, df_validation.predicted.values)
    precision = precision_score(df_validation.label.values, df_validation.predicted.values)
    recall = recall_score(df_validation.label.values, df_validation.predicted.values, zero_division=np.nan)
    accuracy = accuracy_score(df_validation.label.values, df_validation.predicted.values)
    tn, fp, fn, tp = confusion_matrix(df_validation.label.values, df_validation.predicted.values, labels=[0, 1]).ravel()
    fpr = fp / (fp + tn)

    print(f"Writing validation results to {directory}/results_val.csv")
    with open(f'{directory}/results_val.csv', 'w') as fres:
        print(HEADER, file=fres)
        print(','.join([str(x) for x in row]),file=fres)


# close log file
logf.close()

# now we have computed the metrics for the sketch alone, we can apply sifter sampling

if sampler:
    df_test['predicted'] = sampled_by_sifter
    
if save_to_disk is not None:
    df_test[['label', 'predicted', 'score']].to_csv(f'{directory}/classification.csv')


####
# dynamic frequency sampling task
if task == 'dynamic_sampling':
    
    print(f"==> Dynamic sampling with threshold {threshold}")

    value_cols = []
    for x in df_test.columns:
        if 'value' in x:
            value_cols.append(x)

    # work with original (unnormalized) data for evaluation (here we already sampled)
    df = df_test_original.copy()

    # add predictions and initialize sampled column
    df['predicted'] = df_test['predicted']
    df['sampled'] = False

    # every 30 seconds we always sample with a baseline
    idx = df.resample('30s', closed='left', label='left').first().index
    df.loc[idx, 'sampled'] = True
    print("==> Num baseline samples", df.loc[idx,'sampled'].sum())

    #baseline = df.loc[idx,:]
    #baseline.plot.line(y='value_40', style='.-')

    # here is the sampling logic
    print("==> Num anomalies found", df['predicted'].sum())

    df.loc[df['predicted']==1, 'sampled'] = True

    # here we discard samples when not predicted, so df contains result after sketch
    df.loc[df['sampled'] == False, value_cols] = np.nan
    df = df.bfill()

    print("==> Num sampled", df['sampled'].sum())
    
    # plot sampled version of the signal
    #df.plot.line(y='value_40', style='.-')
    #plt.show()

    #
    # should generalize this to all signals and plot the average vs 
    # the bandwidth that we would use for different thresholds
    from scipy import signal

    ratios = []
    num_samples = []
    sampled_metrics = []

    for v in value_cols:
        
        # sig_sampled = df.loc[:'2023-12-04 10:56:00+01:00',v].to_numpy()
        sig_sampled = df[v].to_numpy()
        # sig = df_test.loc[:'2023-12-04 10:56:00+01:00',v].to_numpy()
        sig = df_test_original[v].to_numpy()

        corr = signal.correlate(sig_sampled, sig)
        autocorr = signal.correlate(sig, sig)
        lags = signal.correlation_lags(len(sig), len(sig_sampled))
        lag0 = np.where(lags == 0)[0]
        
        if autocorr[lag0] != 0:
            # autocorr[lag0] is zero iff sig is all zero, in this case discard
            ratio =  corr[lag0] / autocorr[lag0]
            ratios.append(ratio[0])
            sampled_metrics.append(v)

        # this is equal for all metrics
        # num_samples.append(df.loc[:'2023-12-04 10:56:00+01:00','sampled'].sum())

    # directory_s = f'{save_to_disk}/{SERVICE}/k{k}_l{l}/'
    # if not os.path.exists(directory_s):
    #     os.makedirs(directory_s)
    # print('Writing to ', directory_s)


    res = pd.DataFrame({
        'correlations': ratios,
        'metric': sampled_metrics,
        })
    # add number of samples taken and threshold
    res["num_samples"] = df['sampled'].sum()
    res['threshold'] = threshold_p

    res.dropna(inplace=True)
    res.to_csv(f'{directory}/ratios-threshold-{threshold_p:.1f}.csv')

    print(f"==> Avg correlation {np.mean(res['correlations']):.3f} +- {np.std(res['correlations']):.3f}")

    #%% plot sampled values
    #df.loc[df['sampled'], 'value_65'].plot.line(ls='-', marker='o')
    #plt.show()

#%%
"""
    - Plots the list of metrics specified in IDs
    (you probably then need to adjust the legends)
    - On the other axis plot the anomaly score, and highlights in
    red the anomalous points
"""

if task == 'plot_metrics_hpa':
    AID=None
    fig, ax1 = plt.subplots(figsize=(5,2.5))
    #ax2 = ax1.twinx()
    
    if AID is not None:
        data = df_test[anomalies[AID][0]:anomalies[AID][1]]
    else:
        data = df_test

    # plot metric value
    for ID in ids:
        data.plot.line(
            y=f'value_{ID}', 
            ax = ax1,
            style=':',
            label='load',
            color='dodgerblue')
    #ax1.legend(bbox_to_anchor=(0.2, 1.2))
    handles1,labels1 = ax1.get_legend_handles_labels()

    ax2 = data[data['score'] > threshold].plot.line(
        y='score', 
        style='*', 
        color='r',
        label='anomalous',
        secondary_y=True,
        ax=ax1) # notice here ax1, means we use secondary axis starting from here
    
    # plot score
    data.plot.line(
        y='score',
        color='gray',
        lw = 0.75,
        secondary_y=True,
        label='score',
        ax=ax2)
   # ax2.legend(bbox_to_anchor=(0.62, 1.2), loc='upper center', ncol=2)
    
    handles2,labels2 = ax2.get_legend_handles_labels()

    plt.axhline(threshold, color='k', ls=':', lw=1.5)

    ax1.set_ylabel('Normalized CPU')
    ax2.set_ylabel('Anomaly Score')
    ax1.set_xlabel('Collection Timestamp')
    #ax1.legend(bbox_to_anchor=(0.1, 1.2), loc='upper center', ncol=1)
    
    # we join all handles so that we manage a single legend object
    ax1.legend(handles1+handles2, 
               labels1+labels2, 
               ncol=3,
               bbox_to_anchor=(1.05, 1.2))

    #plt.title(f'Anomaly Interval #{AID}')
    #ax2.set_ylabel('score')
    if save_to_disk is not None:
        mysavefig(f'{directory}/fig9', bbox_inches='tight', verbose=False)
    else:
        plt.show()