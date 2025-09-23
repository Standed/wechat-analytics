#!/bin/bash
set -e

# WeChat Analytics Service Installation Script
# Installs the application as a systemd service for production deployment

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Script configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
SERVICE_NAME="wechat-analytics"
SERVICE_USER="wechat"
INSTALL_DIR="/opt/wechat-analytics"

# Logging functions
log() {
    echo -e "${GREEN}[$(date '+%Y-%m-%d %H:%M:%S')] $1${NC}"
}

warn() {
    echo -e "${YELLOW}[$(date '+%Y-%m-%d %H:%M:%S')] WARNING: $1${NC}"
}

error() {
    echo -e "${RED}[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: $1${NC}"
}

info() {
    echo -e "${BLUE}[$(date '+%Y-%m-%d %H:%M:%S')] INFO: $1${NC}"
}

# Help function
show_help() {
    cat << EOF
WeChat Analytics Service Installation Script

Usage: $0 [OPTIONS] ACTION

ACTIONS:
    install     Install the service
    uninstall   Remove the service
    update      Update the service
    status      Show service status
    start       Start the service
    stop        Stop the service
    restart     Restart the service
    logs        Show service logs

OPTIONS:
    --user USER         Service user [default: wechat]
    --install-dir DIR   Installation directory [default: /opt/wechat-analytics]
    --no-user-create    Don't create service user
    -h, --help          Show this help message

EXAMPLES:
    sudo $0 install                     # Install service with default settings
    sudo $0 --user myuser install       # Install with custom user
    sudo $0 status                      # Check service status
    sudo $0 logs                        # View service logs

Note: This script requires root privileges for installation.

EOF
}

# Parse arguments
parse_args() {
    CREATE_USER=true
    ACTION=""

    while [[ $# -gt 0 ]]; do
        case $1 in
            --user)
                SERVICE_USER="$2"
                shift 2
                ;;
            --install-dir)
                INSTALL_DIR="$2"
                shift 2
                ;;
            --no-user-create)
                CREATE_USER=false
                shift
                ;;
            -h|--help)
                show_help
                exit 0
                ;;
            install|uninstall|update|status|start|stop|restart|logs)
                ACTION="$1"
                shift
                ;;
            *)
                error "Unknown option: $1"
                show_help
                exit 1
                ;;
        esac
    done

    if [[ -z "$ACTION" ]]; then
        error "No action specified"
        show_help
        exit 1
    fi
}

# Check prerequisites
check_prerequisites() {
    # Check if running as root
    if [[ $EUID -ne 0 ]] && [[ "$ACTION" =~ ^(install|uninstall|update|start|stop|restart)$ ]]; then
        error "This script must be run as root for $ACTION action"
        exit 1
    fi

    # Check if systemd is available
    if ! command -v systemctl >/dev/null 2>&1; then
        error "systemd is not available on this system"
        exit 1
    fi

    # Check if Python 3.9+ is available
    if ! command -v python3 >/dev/null 2>&1; then
        error "Python 3 is not installed"
        exit 1
    fi

    local python_version
    python_version=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1-2)
    if ! python3 -c "import sys; exit(0 if sys.version_info >= (3, 9) else 1)"; then
        error "Python 3.9 or higher is required (found: $python_version)"
        exit 1
    fi
}

# Create service user
create_service_user() {
    if [[ "$CREATE_USER" == "false" ]]; then
        log "Skipping user creation as requested"
        return
    fi

    if id "$SERVICE_USER" &>/dev/null; then
        log "User $SERVICE_USER already exists"
    else
        log "Creating service user: $SERVICE_USER"
        useradd --system --home-dir "$INSTALL_DIR" --shell /bin/false "$SERVICE_USER"
        log "Service user created"
    fi
}

# Install application
install_application() {
    log "Installing WeChat Analytics to $INSTALL_DIR..."

    # Create installation directory
    mkdir -p "$INSTALL_DIR"

    # Copy application files
    cp -r "$PROJECT_DIR"/* "$INSTALL_DIR/"

    # Create data and log directories
    mkdir -p "$INSTALL_DIR"/{data,logs,backups}

    # Create virtual environment
    log "Creating Python virtual environment..."
    python3 -m venv "$INSTALL_DIR/venv"

    # Activate virtual environment and install dependencies
    source "$INSTALL_DIR/venv/bin/activate"
    pip install --upgrade pip
    pip install -r "$INSTALL_DIR/requirements.txt"

    # Install Playwright browsers
    python -m playwright install chromium

    # Set proper ownership
    chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"

    # Set proper permissions
    chmod -R 755 "$INSTALL_DIR"
    chmod -R 775 "$INSTALL_DIR"/{data,logs,backups}

    log "Application installation completed"
}

# Create systemd service file
create_service_file() {
    log "Creating systemd service file..."

    cat > "/etc/systemd/system/$SERVICE_NAME.service" << EOF
[Unit]
Description=WeChat Official Account Analytics System
Documentation=file://$INSTALL_DIR/README.md
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$INSTALL_DIR
Environment=PYTHONPATH=$INSTALL_DIR
Environment=PYTHONUNBUFFERED=1
ExecStart=$INSTALL_DIR/venv/bin/python -m src.wechat_analytics --daemon --config config.yaml
ExecReload=/bin/kill -HUP \$MAINPID
KillMode=mixed
KillSignal=SIGTERM
TimeoutStopSec=30
Restart=always
RestartSec=10
StartLimitInterval=60
StartLimitBurst=3

# Security settings
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=$INSTALL_DIR/data $INSTALL_DIR/logs $INSTALL_DIR/backups
ProtectHome=true
ProtectControlGroups=true
ProtectKernelModules=true
ProtectKernelTunables=true
RestrictRealtime=true
RestrictNamespaces=true
RestrictSUIDSGID=true

# Resource limits
LimitNOFILE=65536
LimitNPROC=4096
MemoryLimit=2G
CPUQuota=100%

# Logging
StandardOutput=journal
StandardError=journal
SyslogIdentifier=$SERVICE_NAME

[Install]
WantedBy=multi-user.target
EOF

    # Create service override directory for custom configurations
    mkdir -p "/etc/systemd/system/$SERVICE_NAME.service.d"

    # Create logrotate configuration
    cat > "/etc/logrotate.d/$SERVICE_NAME" << EOF
$INSTALL_DIR/logs/*.log {
    daily
    missingok
    rotate 30
    compress
    delaycompress
    notifempty
    copytruncate
    su $SERVICE_USER $SERVICE_USER
}
EOF

    # Reload systemd
    systemctl daemon-reload

    log "Systemd service file created"
}

# Install service
install_service() {
    log "Installing WeChat Analytics service..."

    check_prerequisites
    create_service_user
    install_application
    create_service_file

    # Enable service
    systemctl enable "$SERVICE_NAME"

    log "Service installation completed"
    log "To start the service, run: systemctl start $SERVICE_NAME"
    log "To check status, run: systemctl status $SERVICE_NAME"
    log "To view logs, run: journalctl -u $SERVICE_NAME -f"
}

# Uninstall service
uninstall_service() {
    log "Uninstalling WeChat Analytics service..."

    # Stop and disable service
    if systemctl is-active --quiet "$SERVICE_NAME"; then
        systemctl stop "$SERVICE_NAME"
    fi

    if systemctl is-enabled --quiet "$SERVICE_NAME"; then
        systemctl disable "$SERVICE_NAME"
    fi

    # Remove service files
    rm -f "/etc/systemd/system/$SERVICE_NAME.service"
    rm -rf "/etc/systemd/system/$SERVICE_NAME.service.d"
    rm -f "/etc/logrotate.d/$SERVICE_NAME"

    # Reload systemd
    systemctl daemon-reload
    systemctl reset-failed

    # Ask about removing installation directory
    read -p "Remove installation directory $INSTALL_DIR? [y/N]: " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        rm -rf "$INSTALL_DIR"
        log "Installation directory removed"
    fi

    # Ask about removing service user
    if [[ "$CREATE_USER" == "true" ]]; then
        read -p "Remove service user $SERVICE_USER? [y/N]: " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
            userdel "$SERVICE_USER"
            log "Service user removed"
        fi
    fi

    log "Service uninstallation completed"
}

# Update service
update_service() {
    log "Updating WeChat Analytics service..."

    # Stop service
    if systemctl is-active --quiet "$SERVICE_NAME"; then
        systemctl stop "$SERVICE_NAME"
        log "Service stopped"
    fi

    # Backup current installation
    local backup_dir="/tmp/${SERVICE_NAME}-backup-$(date +%Y%m%d-%H%M%S)"
    if [[ -d "$INSTALL_DIR" ]]; then
        cp -r "$INSTALL_DIR" "$backup_dir"
        log "Current installation backed up to: $backup_dir"
    fi

    # Update application files (preserve data and logs)
    log "Updating application files..."
    rsync -av --exclude='data/' --exclude='logs/' --exclude='venv/' "$PROJECT_DIR/" "$INSTALL_DIR/"

    # Update Python dependencies
    source "$INSTALL_DIR/venv/bin/activate"
    pip install --upgrade -r "$INSTALL_DIR/requirements.txt"

    # Update Playwright browsers if needed
    python -m playwright install chromium

    # Set proper ownership
    chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"

    # Start service
    systemctl start "$SERVICE_NAME"

    log "Service update completed"
    log "Backup available at: $backup_dir"
}

# Show service status
show_status() {
    log "WeChat Analytics Service Status:"
    echo

    # Service status
    systemctl status "$SERVICE_NAME" --no-pager -l

    echo
    log "Recent logs:"
    journalctl -u "$SERVICE_NAME" --no-pager -n 10
}

# Show service logs
show_logs() {
    journalctl -u "$SERVICE_NAME" -f
}

# Start service
start_service() {
    log "Starting WeChat Analytics service..."
    systemctl start "$SERVICE_NAME"
    log "Service started"
}

# Stop service
stop_service() {
    log "Stopping WeChat Analytics service..."
    systemctl stop "$SERVICE_NAME"
    log "Service stopped"
}

# Restart service
restart_service() {
    log "Restarting WeChat Analytics service..."
    systemctl restart "$SERVICE_NAME"
    log "Service restarted"
}

# Main function
main() {
    case "$ACTION" in
        install)
            install_service
            ;;
        uninstall)
            uninstall_service
            ;;
        update)
            update_service
            ;;
        status)
            show_status
            ;;
        start)
            start_service
            ;;
        stop)
            stop_service
            ;;
        restart)
            restart_service
            ;;
        logs)
            show_logs
            ;;
        *)
            error "Unknown action: $ACTION"
            show_help
            exit 1
            ;;
    esac
}

# Parse arguments and run
parse_args "$@"
main