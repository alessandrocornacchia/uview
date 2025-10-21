#!/bin/bash
# Script to compare multiple anomaly detectors on a given service
# with support for testing different contamination levels

# HARDCODED CONTAMINATION VALUES
# Edit this array to test different contamination levels
CONTAMINATIONS=("0.01")
# CONTAMINATIONS=("0.01" "0.05" "0.10" "0.30" "0.50" "0.70" "0.90")
K=10

print_usage() {
    echo "Usage: $0 EXPERIMENT_ID SERVICE_NAME [DETECTOR1 DETECTOR2 ...]"
    echo ""
    echo "Required arguments:"
    echo "  EXPERIMENT_ID          Experiment identifier"
    echo "  SERVICE_NAME          Service name to analyze"
    echo ""
    echo "Optional arguments:"
    echo "  DETECTOR1 DETECTOR2...  List of detectors to test"
    echo "                         Default: all (vae knn pca lof iforest ocsvm mcd gmm)"
    echo ""
    echo "Contamination levels (hardcoded): ${CONTAMINATIONS[@]}"
    echo ""
    echo "Examples:"
    echo "  # Test all detectors with hardcoded contamination levels"
    echo "  $0 nsdi26 frontend"
    echo ""
    echo "  # Test specific detectors"
    echo "  $0 nsdi26 frontend vae knn pca"
    echo ""
    echo "To modify contamination levels, edit the CONTAMINATIONS array in this script."
}

if [ "$#" -lt 2 ]; then
    print_usage
    exit 1
fi

EXPERIMENT_ID=$1
SERVICE_NAME=$2
shift 2

# If specific detectors provided, use them; otherwise use all
if [ "$#" -gt 0 ]; then
    DETECTORS=("$@")
else
    DETECTORS=("vae" "knn" "pca")
fi

echo "=========================================="
echo "Comparing Anomaly Detectors"
echo "=========================================="
echo "Experiment:     $EXPERIMENT_ID"
echo "Service:        $SERVICE_NAME"
echo "Detectors:      ${DETECTORS[@]}"
echo "Contamination:  ${CONTAMINATIONS[@]}"
echo "=========================================="
echo ""

total_runs=$((${#DETECTORS[@]} * ${#CONTAMINATIONS[@]}))
current_run=0

# Run each combination of detector and contamination
for contamination in "${CONTAMINATIONS[@]}"; do
    echo ""
    echo "########## Testing with contamination = $contamination ##########"
    echo ""
    
    for detector in "${DETECTORS[@]}"; do
        current_run=$((current_run + 1))
        echo "[$current_run/$total_runs] Running $detector detector with contamination=$contamination..."
        
        python AD.py --id "$EXPERIMENT_ID" \
                     --service "$SERVICE_NAME" \
                     --detector "$detector" \
                     --contamination "$contamination" \
                     --plot \
                     --k "$K"

        
        if [ $? -ne 0 ]; then
            echo "⚠️  Warning: $detector failed with contamination=$contamination"
        fi
        echo ""
    done
done

echo "=========================================="
echo "✓ All $total_runs detector runs completed!"
echo "=========================================="
echo ""
echo "To compare results, run:"
echo "python compare_results.py --id $EXPERIMENT_ID --service $SERVICE_NAME"
