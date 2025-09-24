#!/bin/bash

# Script to update kubelet service configuration and restart the service
# Usage: ./set-housekeeping.sh <housekeeping_with_time_unit>
# Example: ./set-housekeeping.sh 1

set -e  # Exit on any error

KUBELET_DROPIN_DIR="/etc/systemd/system/kubelet.service.d"
KUBELET_DROPIN_FILE="$KUBELET_DROPIN_DIR/10-kubeadm.conf"
BACKUP_FILE="$KUBELET_DROPIN_FILE.backup.$(date +%Y%m%d_%H%M%S)"

# Check if housekeeping interval parameter is provided
if [[ $# -ne 1 ]]; then
    echo "Usage: $0 <housekeeping_with_time_unit>"
    echo "Example: $0 1"
    echo "Example: $0 30"
    exit 1
fi

HOUSEKEEPING_STRING="$1"

# Validate that the parameter is a positive number
if ! [[ "$HOUSEKEEPING_STRING" =~ ^[0-9]+$ ]] || [[ "$HOUSEKEEPING_STRING" -eq 0 ]]; then
    echo "Error: housekeeping_seconds must be a positive integer"
    exit 1
fi

echo "Starting kubelet service update process with housekeeping interval: ${HOUSEKEEPING_STRING}..."

# Check if running as root
if [[ $EUID -ne 0 ]]; then
   echo "This script must be run as root (use sudo)" 
   exit 1
fi

# Backup existing configuration
if [[ -f "$KUBELET_DROPIN_FILE" ]]; then
    echo "Creating backup of existing configuration..."
    cp "$KUBELET_DROPIN_FILE" "$BACKUP_FILE"
    echo "Backup created at: $BACKUP_FILE"
fi

# Function to update kubelet configuration
update_kubelet_config() {
    echo "Updating kubelet configuration..."
    
    # Check if the line already contains --housekeeping-interval and remove it first
    if grep -q "KUBELET_CONFIG_ARGS.*--housekeeping-interval" "$KUBELET_DROPIN_FILE"; then
        echo "Removing existing housekeeping interval configuration..."
        sed -i 's/ *--housekeeping-interval=[0-9]*s//g' "$KUBELET_DROPIN_FILE"
    fi
    
    # Update the KUBELET_CONFIG_ARGS line to add the new --housekeeping-interval
    sed -i "s|Environment=\"KUBELET_CONFIG_ARGS=--config=/var/lib/kubelet/config.yaml\"|Environment=\"KUBELET_CONFIG_ARGS=--config=/var/lib/kubelet/config.yaml  --housekeeping-interval=${HOUSEKEEPING_STRING}s\"|g" "$KUBELET_DROPIN_FILE"
    
    # Verify the change was made
    if grep -q "KUBELET_CONFIG_ARGS.*--housekeeping-interval=${HOUSEKEEPING_STRING}" "$KUBELET_DROPIN_FILE"; then
        echo "✓ Configuration updated successfully"
        echo "Updated line:"
        grep "KUBELET_CONFIG_ARGS" "$KUBELET_DROPIN_FILE"
    else
        echo "✗ Failed to update configuration"
        exit 1
    fi
}

# Function to restart kubelet service
restart_kubelet() {
    echo "Reloading systemd daemon..."
    systemctl daemon-reload
    
    echo "Restarting kubelet service..."
    systemctl restart kubelet
    
    echo "Checking kubelet service status..."
    if systemctl is-active --quiet kubelet; then
        echo "✓ Kubelet service is running successfully"
    else
        echo "✗ Kubelet service failed to start"
        echo "Service status:"
        systemctl status kubelet --no-pager -l
        exit 1
    fi
}

# Main execution
main() {
    # Check if kubelet dropin directory exists
    if [[ ! -d "$KUBELET_DROPIN_DIR" ]]; then
        echo "Error: Kubelet dropin directory not found: $KUBELET_DROPIN_DIR"
        exit 1
    fi
    
    # Check if kubelet dropin file exists
    if [[ ! -f "$KUBELET_DROPIN_FILE" ]]; then
        echo "Error: Kubelet dropin file not found: $KUBELET_DROPIN_FILE"
        exit 1
    fi
    
    # Show current configuration
    echo "Current KUBELET_CONFIG_ARGS configuration:"
    grep "KUBELET_CONFIG_ARGS" "$KUBELET_DROPIN_FILE" || echo "Line not found"
    echo ""
    
    # Update configuration
    update_kubelet_config
    
    # Restart kubelet service
    restart_kubelet
    
    echo "Kubelet service update completed successfully with housekeeping interval: ${HOUSEKEEPING_STRING}!"
}

# Run main function
main "$@"