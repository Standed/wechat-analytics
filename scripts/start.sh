#!/bin/bash
set -e

# WeChat Analytics Start Script
# Simple startup script for development and testing

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Script configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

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
WeChat Analytics Start Script

Usage: $0 [OPTIONS] [MODE]

MODES:
    daemon                  Start as daemon (default)
    manual-collection [N]   Run manual data collection for N days
    manual-sync            Run manual synchronization
    status                 Show system status
    test                   Run basic functionality test

OPTIONS:
    -v, --virtual-env      Use virtual environment
    -d, --development      Run in development mode
    -h, --help             Show this help message

EXAMPLES:
    $0                              # Start daemon
    $0 manual-collection 7          # Collect data for last 7 days
    $0 status                       # Show system status
    $0 -d daemon                    # Start in development mode
    $0 -v test                      # Run test with virtual environment

EOF
}

# Parse arguments
parse_args() {
    USE_VENV=false
    DEVELOPMENT_MODE=false
    MODE="daemon"
    DAYS=""

    while [[ $# -gt 0 ]]; do
        case $1 in
            -v|--virtual-env)
                USE_VENV=true
                shift
                ;;
            -d|--development)
                DEVELOPMENT_MODE=true
                shift
                ;;
            -h|--help)
                show_help
                exit 0
                ;;
            manual-collection)
                MODE="manual-collection"
                if [[ -n "$2" && "$2" =~ ^[0-9]+$ ]]; then
                    DAYS="$2"
                    shift
                fi
                shift
                ;;
            manual-sync|status|test|daemon)
                MODE="$1"
                shift
                ;;
            *)
                error "Unknown option: $1"
                show_help
                exit 1
                ;;
        esac
    done
}

# Check Python environment
check_python_env() {
    log "Checking Python environment..."

    # Check if we're in project directory
    cd "$PROJECT_DIR"

    # Activate virtual environment if requested
    if [[ "$USE_VENV" == "true" ]]; then
        if [[ -d "venv" ]]; then
            source venv/bin/activate
            log "Virtual environment activated"
        else
            warn "Virtual environment not found, creating one..."
            python3 -m venv venv
            source venv/bin/activate
            pip install --upgrade pip
            pip install -r requirements.txt
            log "Virtual environment created and activated"
        fi
    fi

    # Check Python version
    local python_version
    python_version=$(python --version 2>&1 | cut -d' ' -f2)
    info "Using Python version: $python_version"

    # Check if required packages are installed
    local required_packages=("playwright" "pandas" "loguru" "apscheduler" "pyyaml")
    local missing_packages=()

    for package in "${required_packages[@]}"; do
        if ! python -c "import $package" >/dev/null 2>&1; then
            missing_packages+=("$package")
        fi
    done

    if [[ ${#missing_packages[@]} -gt 0 ]]; then
        warn "Missing packages: ${missing_packages[*]}"
        warn "Installing missing packages..."
        pip install "${missing_packages[@]}"
    fi

    # Check Playwright browsers
    if ! python -c "from playwright.sync_api import sync_playwright; p = sync_playwright().start(); p.chromium.launch(); p.stop()" >/dev/null 2>&1; then
        warn "Playwright browsers not installed, installing..."
        python -m playwright install chromium
    fi

    log "Python environment check completed"
}

# Setup environment
setup_environment() {
    log "Setting up environment..."

    # Create necessary directories
    mkdir -p data logs

    # Check for .env file
    if [[ ! -f ".env" ]]; then
        if [[ -f ".env.example" ]]; then
            cp .env.example .env
            warn ".env file created from .env.example"
            warn "Please edit .env file with your configuration"
        else
            warn ".env file not found, using defaults"
        fi
    fi

    # Set development mode environment variables
    if [[ "$DEVELOPMENT_MODE" == "true" ]]; then
        export LOG_LEVEL="DEBUG"
        export HEADLESS="false"
        info "Development mode enabled"
    fi

    log "Environment setup completed"
}

# Run basic functionality test
run_test() {
    log "Running basic functionality test..."

    # Test imports
    python -c "
import sys
sys.path.insert(0, '.')

try:
    from src.wechat_analytics import WeChatAnalytics
    from src.local_storage import LocalStorage
    from src.monitoring import MetricsCollector
    print('✓ All imports successful')
except ImportError as e:
    print(f'✗ Import error: {e}')
    sys.exit(1)

# Test basic initialization
try:
    analytics = WeChatAnalytics()
    print('✓ WeChatAnalytics initialization successful')
except Exception as e:
    print(f'✗ WeChatAnalytics initialization failed: {e}')
    sys.exit(1)

print('✓ Basic functionality test passed')
"

    if [[ $? -eq 0 ]]; then
        log "Basic functionality test PASSED"
    else
        error "Basic functionality test FAILED"
        exit 1
    fi
}

# Start application
start_application() {
    log "Starting WeChat Analytics in $MODE mode..."

    case "$MODE" in
        "daemon")
            python -m src.wechat_analytics --daemon --config config.yaml
            ;;
        "manual-collection")
            if [[ -n "$DAYS" ]]; then
                python -m src.wechat_analytics --manual-collection "$DAYS" --config config.yaml
            else
                python -m src.wechat_analytics --manual-collection 1 --config config.yaml
            fi
            ;;
        "manual-sync")
            python -m src.wechat_analytics --manual-sync --config config.yaml
            ;;
        "status")
            python -m src.wechat_analytics --status --config config.yaml
            ;;
        "test")
            run_test
            ;;
        *)
            error "Unknown mode: $MODE"
            exit 1
            ;;
    esac
}

# Handle graceful shutdown
cleanup() {
    log "Received shutdown signal, cleaning up..."
    # Kill any child processes
    pkill -P $$ 2>/dev/null || true
    log "Cleanup completed"
    exit 0
}

# Trap signals for graceful shutdown
trap cleanup SIGINT SIGTERM

# Main function
main() {
    log "WeChat Analytics System Startup"
    log "Project directory: $PROJECT_DIR"

    # Change to project directory
    cd "$PROJECT_DIR"

    # Setup
    check_python_env
    setup_environment

    # Start application
    start_application
}

# Parse arguments and run
parse_args "$@"
main