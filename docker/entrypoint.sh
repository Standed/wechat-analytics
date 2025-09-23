#!/bin/bash
set -e

# WeChat Analytics System Entry Point
# Handles initialization, environment setup, and process management

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Logging function
log() {
    echo -e "${GREEN}[$(date '+%Y-%m-%d %H:%M:%S')] $1${NC}"
}

warn() {
    echo -e "${YELLOW}[$(date '+%Y-%m-%d %H:%M:%S')] WARNING: $1${NC}"
}

error() {
    echo -e "${RED}[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: $1${NC}"
}

# Function to check environment variables
check_environment() {
    log "Checking environment configuration..."

    # Required environment variables
    local required_vars=(
        "FEISHU_APP_ID"
        "FEISHU_APP_SECRET"
    )

    local missing_vars=()

    for var in "${required_vars[@]}"; do
        if [[ -z "${!var}" ]]; then
            missing_vars+=("$var")
        fi
    done

    if [[ ${#missing_vars[@]} -gt 0 ]]; then
        warn "Missing environment variables: ${missing_vars[*]}"
        warn "Feishu integration will be disabled"
    else
        log "All required environment variables are set"
    fi

    # Optional but recommended variables
    local optional_vars=(
        "LOG_LEVEL"
        "HEADLESS"
        "BROWSER_TYPE"
    )

    for var in "${optional_vars[@]}"; do
        if [[ -z "${!var}" ]]; then
            warn "Optional environment variable $var not set, using defaults"
        fi
    done
}

# Function to initialize directories
initialize_directories() {
    log "Initializing application directories..."

    local dirs=(
        "/app/data"
        "/app/logs"
        "/app/data/backup"
        "/app/data/export"
    )

    for dir in "${dirs[@]}"; do
        if [[ ! -d "$dir" ]]; then
            mkdir -p "$dir"
            log "Created directory: $dir"
        fi
    done

    # Set proper permissions
    chmod 755 /app/data /app/logs
    log "Directory initialization completed"
}

# Function to setup configuration
setup_configuration() {
    log "Setting up configuration..."

    # Copy default config if none exists
    if [[ ! -f "/app/config.yaml" ]] && [[ -f "/app/config/config.yaml" ]]; then
        cp "/app/config/config.yaml" "/app/config.yaml"
        log "Copied default configuration"
    fi

    # Create .env file from environment variables
    cat > /app/.env << EOF
# Auto-generated environment configuration
# Generated at $(date)

# WeChat Configuration
WECHAT_LOGIN_URL=${WECHAT_LOGIN_URL:-https://wx.qq.com/}
WECHAT_MP_LOGIN_URL=${WECHAT_MP_LOGIN_URL:-https://mp.weixin.qq.com/}
WECHAT_TIMEOUT=${WECHAT_TIMEOUT:-30}

# Browser Configuration
HEADLESS=${HEADLESS:-true}
BROWSER_TYPE=${BROWSER_TYPE:-chromium}
USER_AGENT=${USER_AGENT:-Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36}

# Anti-Detection Settings
STEALTH_MODE=${STEALTH_MODE:-true}
VIEWPORT_WIDTH=${VIEWPORT_WIDTH:-1366}
VIEWPORT_HEIGHT=${VIEWPORT_HEIGHT:-768}

# Logging
LOG_LEVEL=${LOG_LEVEL:-INFO}
LOG_FILE=${LOG_FILE:-logs/app.log}

# Data Storage
DATA_DIR=${DATA_DIR:-data}
EXPORT_FORMAT=${EXPORT_FORMAT:-csv}

# Feishu Integration Configuration
FEISHU_APP_ID=${FEISHU_APP_ID:-}
FEISHU_APP_SECRET=${FEISHU_APP_SECRET:-}
FEISHU_FOLDER_TOKEN=${FEISHU_FOLDER_TOKEN:-}

# Sync Configuration
FEISHU_AUTO_SYNC=${FEISHU_AUTO_SYNC:-true}
FEISHU_SYNC_INTERVAL=${FEISHU_SYNC_INTERVAL:-3600}
FEISHU_SYNC_BATCH_SIZE=${FEISHU_SYNC_BATCH_SIZE:-100}
FEISHU_TABLE_PREFIX=${FEISHU_TABLE_PREFIX:-WeChat Analytics}
EOF

    log "Environment configuration file created"
}

# Function to check system health
health_check() {
    log "Performing system health check..."

    # Check Python environment
    if ! python --version > /dev/null 2>&1; then
        error "Python is not available"
        exit 1
    fi

    # Check required Python packages
    local required_packages=(
        "playwright"
        "pandas"
        "loguru"
        "apscheduler"
    )

    for package in "${required_packages[@]}"; do
        if ! python -c "import $package" > /dev/null 2>&1; then
            error "Required Python package '$package' is not installed"
            exit 1
        fi
    done

    # Check Playwright browsers
    if ! python -c "from playwright.sync_api import sync_playwright; p = sync_playwright().start(); p.chromium.launch(); p.stop()" > /dev/null 2>&1; then
        warn "Playwright browser check failed, attempting to install..."
        playwright install chromium
    fi

    log "System health check completed successfully"
}

# Function to run database migrations/setup
setup_database() {
    log "Setting up database..."

    # Run any necessary database initialization
    python -c "
import asyncio
from src.local_storage import LocalStorage
from src.monitoring import MetricsCollector

async def setup():
    storage = LocalStorage()
    await storage.initialize()
    await storage.close()

    collector = MetricsCollector()
    # Database is initialized in constructor

    print('Database setup completed')

asyncio.run(setup())
" || {
        error "Database setup failed"
        exit 1
    }

    log "Database setup completed"
}

# Function to start the application
start_application() {
    local mode="$1"

    log "Starting WeChat Analytics System in $mode mode..."

    case "$mode" in
        "daemon")
            exec python -m src.wechat_analytics --daemon --config config.yaml
            ;;
        "manual-collection")
            local days="${2:-1}"
            exec python -m src.wechat_analytics --manual-collection "$days" --config config.yaml
            ;;
        "manual-sync")
            exec python -m src.wechat_analytics --manual-sync --config config.yaml
            ;;
        "status")
            exec python -m src.wechat_analytics --status --config config.yaml
            ;;
        "bash")
            exec /bin/bash
            ;;
        *)
            error "Unknown mode: $mode"
            error "Available modes: daemon, manual-collection, manual-sync, status, bash"
            exit 1
            ;;
    esac
}

# Function to handle signals for graceful shutdown
cleanup() {
    log "Received shutdown signal, cleaning up..."

    # Kill any child processes
    pkill -P $$

    # Wait a moment for graceful shutdown
    sleep 2

    log "Cleanup completed"
    exit 0
}

# Trap signals for graceful shutdown
trap cleanup SIGINT SIGTERM

# Main execution
main() {
    log "WeChat Analytics System starting up..."
    log "Container ID: $(hostname)"
    log "User: $(whoami)"
    log "Working Directory: $(pwd)"

    # Initialization steps
    check_environment
    initialize_directories
    setup_configuration
    health_check
    setup_database

    # Determine mode from command line arguments
    local mode="${1:-daemon}"

    log "Initialization completed successfully"

    # Start the application
    start_application "$mode" "$2"
}

# Execute main function with all arguments
main "$@"