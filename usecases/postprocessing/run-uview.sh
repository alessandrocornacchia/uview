#!/bin/bash



# Submission parameters for the sketches with grid-search (we had more metrics)
Ls=(15 20 25 30 50)
Ks=(7 10 15 20 30)
Ths=(99 99.9)
Etas=(0 0.1 0.01)


# Ls=(5 8 10)
# Ks=(1 3 5)
# Ths=(99 99.9)
# Etas=(0 0.1 0.01)

# CR parameters for the sketches with grid-search
Ls=(10 15)
Ks=(1 3 5 8)
Ths=(99 99.9)
Etas=(0 0.01 0.1)
Windows=(0) # 0 means no windowing / smoothing


# Sifter parameters
# Ls=(15)
# Ks=(3 5 8)
# Ths=(99 99.9)
# Etas=(0 0.01 0.1)
# Windows=(50) # 0 means no windowing / smoothing


# Global SOTA detectors configuration
SOTA_DETECTORS=("pca" "knn" "vae")

# Usage function
usage() {
    cat << EOF
Usage: $0 <command> <experiment_id>

Commands:
    collect     - Collect metrics and traces from the experiment
    preprocess  - Split datasets into train/validation/test sets
    sketch      - Run FDSketch anomaly detection with grid search
    sota        - Run SOTA detectors (${SOTA_DETECTORS[@]})
    trace       - Generate trace sampling based on detector outputs
    tune        - Find best hyperparameters for all detectors
    all         - Run complete pipeline (collect → preprocess → sketch → sota → hypertune → trace)
    analysis    - Run only the analysis pipeline (preprocess → sketch → sota → hypertune → trace)

Arguments:
    experiment_id    - Name of the experiment folder in \$DATASET_DIR

Examples:
    $0 collect exp_001          # Collect data for experiment exp_001
    $0 analysis exp_001         # Run full analysis pipeline
    $0 sota exp_001             # Run only SOTA detectors
    $0 hypertune exp_001        # Find best hyperparameters

Environment Variables:
    DATASET_DIR                           - Base directory for datasets
    NUM_INJECTIONS_IN_VALIDATION_DATA     - Number of anomalies in validation set

Current Configuration:
    SOTA Detectors: ${SOTA_DETECTORS[@]}
    
EOF
    exit 1
}

# Check number of arguments
if [ $# -ne 2 ]; then
    echo "Error: Invalid number of arguments"
    echo ""
    usage
fi

# make sure to export environment variables if not already done

EXPERIMENT_ID=$2
cd ../experiments/$EXPERIMENT_ID

if [ $? -ne 0 ]; then
    echo -e "\nError: Experiment folder $DATASET_DIR/$EXPERIMENT_ID does not exist\n"
    usage
fi

if [ ! -f .env ]; then
    echo "Error: File .env not found in $DATASET_DIR/$EXPERIMENT_ID"
    usage
fi

set -a
. .env
cd -

echo $EXPERIMENT_ID

# shortcut to this
# alias pyuview="conda run -n uview --live-stream python"

# experiment start time
# assumptions:
# - both loadgen and anomaly injector have been started at the same time 
# - injector waits a transient period before starting to inject anomalies
# note these are automatically enforced when using orchestrator.py

# these variables will have UTC+00 as timezone, because logs are generated on mcnodes which are in UTC+00 
export EXPERIMENT_START_TS="$(cat $DATASET_DIR/$EXPERIMENT_ID/anomalies.log | head -n 1 | cut -f 1 -d ',') UTC+00"

# this is the timestamp where we split between training and test set. The variable is used in split.py
# we include up to 10 anomalies in the training set to serve as validation data for the hyper-parameter tuning.
echo "Using $NUM_INJECTIONS_IN_VALIDATION_DATA anomaly injections in the validation data"

# this is the time we start injection of anomalies
export START_INJECT_TS="$(cat $DATASET_DIR/$EXPERIMENT_ID/anomalies.log | grep "# of targets" | head -n 1 | cut -f 1 -d ',') UTC+00"

# this is the time after N anomalies injected where we split between validation and test set
export N_ANOMALIES_TS="$(cat $DATASET_DIR/$EXPERIMENT_ID/anomalies.log | grep "# of targets" | head -n $NUM_INJECTIONS_IN_VALIDATION_DATA | cut -f 1 -d ',' | tail -n1) UTC+00"

# end of exeperiment after last anomaly is injected (grep on "End of anomaly" string)
export END_INJECT_TS="$(cat $DATASET_DIR/$EXPERIMENT_ID/anomalies.log | grep "End of anomaly" | head -n 1 | cut -f 1 -d ',') UTC+00"


if [ -z "$CONDA_PREFIX" ]; then
    echo "Error: Conda environment not activated!"
    echo "Please activate the uview conda environment first."
    exit 1
fi

# Define services globally
get_services() {
    local services=(
       'productcatalogservice'
       'adservice'
       'cartservice'
       'checkoutservice'
       'currencyservice'
       'emailservice'
       'paymentservice'
       'shippingservice'
       'recommendationservice'
        'redis-cart'
    )

    # Get all service names as defined by the Blueprint wiring spec
    if [[ $EXPERIMENT_ID != *"SockShop"* && $EXPERIMENT_ID != *"online-boutique"* ]]; then
        services=(
            $(cat $APP_DIR/$APP/wiring/specs/$BUILD_NAME.go | egrep -o "\"[^\"]*_service\"" | sed 's/"//g' | uniq)
        )
    fi

    echo "${services[@]}"
}

collect() {
    echo "==========================================================="
    echo "Running data collections..."
    echo "==========================================================="
    echo ""
    ../observability/datacollection/run-collect.sh ${EXPERIMENT_ID}

    if [ $? -ne 0 ]; then
        echo "Error running data collections"
        exit 1
    fi
}

preprocess_datasets() {

    echo "==========================================================="
    echo "Split into training and test..."
    echo "==========================================================="
    echo ""

    # split the dataset into training and test sets
    python ../observability/datacollection/split.py -e ${EXPERIMENT_ID}

    if [ $? -ne 0 ]; then
        echo "Error splitting training and test datasets"
        exit 1
    fi

    echo ""
    echo "==========================================================="
    echo "Plotting metrics for all services..."
    echo "==========================================================="
    echo ""

    # Get services
    Pods=($(get_services))

    # Plot metrics for each service
    for p in "${Pods[@]}"; do
        echo "Plotting metrics for service: $p"
        
        python ./plot-scripts/plot_metrics_timeseries.py -s "$p" -d "$DATASET_DIR/$EXPERIMENT_ID"
        
        if [ $? -ne 0 ]; then
            echo "⚠️  Warning: Failed to plot metrics for service $p"
        fi
    done

    echo ""
    echo "==========================================================="
    echo "✓ Metrics plotting completed for all services!"
    echo "==========================================================="
    echo ""

}

sketch_analysis() {
    echo "==========================================================="
    echo "Running sketches over metrics dataset with parallel execution..."
    echo "==========================================================="
    echo ""

    # parameters for the sketches with grid-search
    # ----------------- parameters -----------------

    # Get services
    Pods=($(get_services))

    # ----------------- run -----------------
    COMMANDS=$(mktemp)

    for p in ${Pods[@]} ; do
        for l in ${Ls[@]} ; do
            for k in ${Ks[@]} ; do
                for th in ${Ths[@]} ; do
                    for eta in ${Etas[@]} ; do
                        for ws in ${Windows[@]} ; do
                            # if k larger than l continue
                            if [ $k -gt $l ]; then
                                continue
                            fi    
                            
                            # cleanup leftover results in service folder for this detector (avoid issues with previous runs)
                            rm -rf $DATASET_DIR/$EXPERIMENT_ID/results/fdsketch/$p

                            echo "python3 ./classify_pod_metrics.py -s \"$p\" \
                            -t \"$EXPERIMENT_ID\" \
                            -l \"$l\" \
                            -k \"$k\" \
                            -th \"$th\" \
                            -d \"$DATASET_DIR/$EXPERIMENT_ID\" \
                            --window-size \"$ws\" \
                            --learning-rate \"$eta\"" >> $COMMANDS # append to command list 

                        done
                    done
                done
            done
        done
    done

    # read from file and execute in batch
    cat $COMMANDS
    python ./parexecute.py < "$COMMANDS"
    rm "$COMMANDS"

    echo ""
    echo "==========================================================="
    echo "✓ Sketch analysis completed for all services!"
    echo "==========================================================="
    echo ""

}


SOTA_detectors() {
    echo "==========================================================="
    echo "Running SOTA detectors (${SOTA_DETECTORS[@]}) over metrics dataset..."
    echo "==========================================================="
    echo ""

    # Get services
    Pods=($(get_services))

    # Run compare_detectors.sh for each service using global SOTA_DETECTORS
    for p in "${Pods[@]}"; do
        echo ""
        echo "########## Running detectors for service: $p ##########"
        echo ""
        
        # cleanup leftover results in service folder for this detector (avoid issues with previous runs)
        for detector in "${SOTA_DETECTORS[@]}"; do
            rm -rf $DATASET_DIR/$EXPERIMENT_ID/results/${detector}/$p
        done

        ./compare_detectors.sh "$EXPERIMENT_ID" "$p" "${SOTA_DETECTORS[@]}"
        
        if [ $? -ne 0 ]; then
            echo "⚠️  Warning: compare_detectors.sh failed for service $p"
        fi
    done

    echo ""
    echo "==========================================================="
    echo "✓ SOTA detectors completed for all services!"
    echo "==========================================================="
}

hypertuning() {

    # All detectors to run hypertuning for (FDSketch + SOTA detectors)
    ALL_DETECTORS=("fdsketch" "${SOTA_DETECTORS[@]}")
    
    for detector in "${ALL_DETECTORS[@]}"; do

        python tuning.py -e=${EXPERIMENT_ID} -d=${detector}
        if [ $? -ne 0 ]; then
            echo "Error evaluating predictions for ${detector}"
            exit 1
        fi

        if [ "$detector" == "fdsketch" ]; then
            # FDSketch requires grid search parameters
            # Convert arrays to comma-separated strings
            Ls_str=$(IFS=,; echo "${Ls[*]}")
            Ks_str=$(IFS=,; echo "${Ks[*]}")
            Ths_str=$(IFS=,; echo "${Ths[*]}")
            Etas_str=$(IFS=,; echo "${Etas[*]}")
            Windows_str=$(IFS=,; echo "${Windows[*]}")

            python merge.py -e=${EXPERIMENT_ID} -d=${detector} --ks "$Ks_str" --ls "$Ls_str" --ths "$Ths_str" --etas "$Etas_str" --windows "$Windows_str"
        else
            # Other detectors
            python merge.py -e=${EXPERIMENT_ID} -d=${detector}
        fi
        
        if [ $? -ne 0 ]; then
            echo "Error merging predictions for ${detector}"
            exit 1
        fi
    done

    echo ""
    echo "==========================================================="
    echo "✓ Hypertuning completed for all detectors!"
    echo "==========================================================="
}


tracing_hook() {

    # Build detector list: fdsketch + SOTA detectors
    ALL_DETECTORS=("fdsketch" "${SOTA_DETECTORS[@]}")
    
    # Convert array to space-separated string for command line
    DETECTOR_ARGS="${ALL_DETECTORS[@]}"
    
    python sketch-tracer.py -e=${EXPERIMENT_ID} -d ${DETECTOR_ARGS} #--skip-static #TODO
    
    if [ $? -ne 0 ]; then
        echo "Error running trace sampling"
        exit 1
    fi
}

# parse cmdline argument and run the desired function
case $1 in
    collect)
        collect
        ;;
    preprocess)
        preprocess_datasets
        ;;
    sketch)
        # preprocess_datasets
        sketch_analysis
        ;;
    vae)
        # preprocess_datasets
        vae_analysis
        ;;
    sota)
        # preprocess_datasets
        SOTA_detectors
        ;;
    trace)
        tracing_hook
        ;;
    tune)
        hypertuning
        ;;
    all)
        collect
        preprocess_datasets
        sketch_analysis
        SOTA_detectors
        hypertuning
        tracing_hook
        ;;
    analysis)
        sketch_analysis
        SOTA_detectors
        hypertuning
        tracing_hook
        ;;
    help|--help|-h)
        usage
        ;;
    *)
        echo "Error: Unknown command '$1'"
        echo ""
        usage
        ;;
esac
