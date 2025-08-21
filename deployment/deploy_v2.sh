#!/bin/bash

# Auto Trigger System v2.0 Deployment Script
# This script sets up the new auto trigger system with flexible scheduling options

set -e  # Exit on any error

echo "🚀 Deploying Auto Trigger System v2.0..."

# Configuration variables
AUTO_TRIGGER_DIR=$(pwd)/TmuxAutoScheduler
LOG_DIR="/var/log"
CRON_FILE="/etc/cron.d/auto-trigger-v2-cron"
SCHEDULER_MODE="${SCHEDULER_MODE:-cron}"  # cron or daemon
CONFIG_FILE="${CONFIG_FILE:-}"

# Function to print colored output
print_status() {
    echo -e "\033[32m✅ $1\033[0m"
}

print_warning() {
    echo -e "\033[33m⚠️  $1\033[0m"
}

print_error() {
    echo -e "\033[31m❌ $1\033[0m"
}

# Check if running as root
if [[ $EUID -ne 0 ]]; then
   print_error "This script must be run as root"
   exit 1
fi

# Check required directories
if [[ ! -d "$AUTO_TRIGGER_DIR" ]]; then
    print_error "Auto trigger directory not found: $AUTO_TRIGGER_DIR"
    exit 1
fi

# # Install system dependencies
# print_status "Installing system dependencies..."
# apt update > /dev/null 2>&1
# apt install -y tmux cron > /dev/null 2>&1

# # Install Python dependencies
# print_status "Installing Python dependencies..."
# pip install psutil pyyaml > /dev/null 2>&1

# Create log directory and files
print_status "Setting up logging..."
mkdir -p "$LOG_DIR"
touch "$LOG_DIR/auto_trigger.log"
touch "$LOG_DIR/auto_trigger_scheduler.log"
chmod 644 "$LOG_DIR/auto_trigger.log" "$LOG_DIR/auto_trigger_scheduler.log"

# Generate default configuration if not exists
CONFIG_PATH="$AUTO_TRIGGER_DIR/config/config.yaml"
if [[ ! -f "$CONFIG_PATH" && -z "$CONFIG_FILE" ]]; then
    print_status "Generating default configuration..."
    cd "$AUTO_TRIGGER_DIR"
    python $AUTO_TRIGGER_DIR/core/auto_trigger_v2.py --generate-config "$CONFIG_PATH"
    print_status "Configuration saved to: $CONFIG_PATH"
fi

# Use custom config if provided
if [[ -n "$CONFIG_FILE" ]]; then
    if [[ -f "$CONFIG_FILE" ]]; then
        CONFIG_PATH="$CONFIG_FILE"
        print_status "Using custom configuration: $CONFIG_FILE"
    else
        print_warning "Custom config file not found: $CONFIG_FILE, using default"
    fi
fi

# Setup scheduling based on mode
case "$SCHEDULER_MODE" in
    "cron")
        print_status "Setting up cron-based scheduling..."
        
        # Create cron configuration
        cat > "$CRON_FILE" << EOF
# Auto Trigger v2.0 Cron Configuration
# Runs every hour at minute 0
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin

0 */1 * * * root cd $AUTO_TRIGGER_DIR && /usr/local/bin/python core/auto_trigger_v2.py --config "$CONFIG_PATH" >> $LOG_DIR/auto_trigger.log 2>&1
EOF
        
        # Set correct permissions
        chmod 0644 "$CRON_FILE"
        
        # Reload cron
        service cron restart > /dev/null 2>&1
        
        print_status "Cron scheduling configured (runs every hour)"
        ;;
        
    "daemon")
        print_status "Setting up daemon-based scheduling..."
        
        # Create systemd service file
        cat > "/etc/systemd/system/auto-trigger-scheduler.service" << EOF
[Unit]
Description=Auto Trigger Scheduler v2.0
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$AUTO_TRIGGER_DIR
ExecStart=/usr/local/bin/python $AUTO_TRIGGER_DIR/core/scheduler.py --config "$CONFIG_PATH" --daemon
Restart=always
RestartSec=10
StandardOutput=append:$LOG_DIR/auto_trigger_scheduler.log
StandardError=append:$LOG_DIR/auto_trigger_scheduler.log

[Install]
WantedBy=multi-user.target
EOF

        # Reload systemd and enable service
        systemctl daemon-reload
        systemctl enable auto-trigger-scheduler.service
        systemctl start auto-trigger-scheduler.service
        
        print_status "Daemon scheduling configured and started"
        ;;
        
    "manual")
        print_status "Manual mode selected - no automatic scheduling configured"
        print_warning "You can run manually with: python $AUTO_TRIGGER_DIR/core/auto_trigger_v2.py"
        ;;
        
    *)
        print_error "Invalid scheduler mode: $SCHEDULER_MODE (use: cron, daemon, or manual)"
        exit 1
        ;;
esac

# Test the system
print_status "Testing system configuration..."
cd "$AUTO_TRIGGER_DIR"

# Test status command
if python $AUTO_TRIGGER_DIR/core/auto_trigger_v2.py --config "$CONFIG_PATH" --status > /dev/null 2>&1; then
    print_status "System test passed"
else
    print_error "System test failed - check configuration"
    exit 1
fi

# Display final status
echo ""
echo "🎉 Auto Trigger System v2.0 deployment completed!"
echo ""
echo "📋 Configuration Summary:"
echo "   Mode: $SCHEDULER_MODE"
echo "   Config: $CONFIG_PATH"
echo "   Logs: $LOG_DIR/auto_trigger.log"

if [[ "$SCHEDULER_MODE" == "daemon" ]]; then
    echo "   Service: auto-trigger-scheduler.service"
    echo ""
    echo "📊 Service Status:"
    systemctl status auto-trigger-scheduler.service --no-pager -l
fi

if [[ "$SCHEDULER_MODE" == "cron" ]]; then
    echo "   Cron: $CRON_FILE"
    echo ""
    echo "📊 Next Cron Runs:"
    # Show next few cron runs if possible
    if command -v crontab > /dev/null; then
        echo "   $(crontab -l | grep auto_trigger | head -1 || echo 'Run: Every hour at minute 0')"
    fi
fi

echo ""
echo "🔧 Management Commands:"
echo "   Status: python $AUTO_TRIGGER_DIR/core/auto_trigger_v2.py --status"
echo "   Run Once: python $AUTO_TRIGGER_DIR/core/auto_trigger_v2.py"
echo "   Cleanup: python $AUTO_TRIGGER_DIR/core/auto_trigger_v2.py --cleanup"

if [[ "$SCHEDULER_MODE" == "daemon" ]]; then
    echo "   Check Service: systemctl status auto-trigger-scheduler"
    echo "   View Logs: journalctl -u auto-trigger-scheduler -f"
    echo "   Stop Service: systemctl stop auto-trigger-scheduler"
    echo "   Start Service: systemctl start auto-trigger-scheduler"
fi

echo ""
echo "📝 Log Files:"
echo "   Main Log: tail -f $LOG_DIR/auto_trigger.log"

if [[ "$SCHEDULER_MODE" == "daemon" ]]; then
    echo "   Scheduler Log: tail -f $LOG_DIR/auto_trigger_scheduler.log"
fi

echo ""
print_status "Deployment complete! System is ready to use."