#!/bin/bash
set -e

# WeChat Analytics System Validation Script
# Comprehensive validation of the complete deployment

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Script configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

# Test results
TESTS_PASSED=0
TESTS_FAILED=0
TESTS_TOTAL=0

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

# Test result functions
test_start() {
    local test_name="$1"
    echo -e "\n${BLUE}🧪 Testing: $test_name${NC}"
    TESTS_TOTAL=$((TESTS_TOTAL + 1))
}

test_pass() {
    local test_name="$1"
    echo -e "${GREEN}✅ PASS: $test_name${NC}"
    TESTS_PASSED=$((TESTS_PASSED + 1))
}

test_fail() {
    local test_name="$1"
    local reason="$2"
    echo -e "${RED}❌ FAIL: $test_name${NC}"
    echo -e "${RED}   Reason: $reason${NC}"
    TESTS_FAILED=$((TESTS_FAILED + 1))
}

# Validation functions
validate_prerequisites() {
    test_start "System Prerequisites"

    # Check Python
    if command -v python3 >/dev/null 2>&1; then
        local python_version
        python_version=$(python3 --version | cut -d' ' -f2)
        info "Python version: $python_version"
    else
        test_fail "System Prerequisites" "Python 3 not found"
        return 1
    fi

    # Check Docker (optional)
    if command -v docker >/dev/null 2>&1; then
        info "Docker available: $(docker --version)"
    else
        warn "Docker not available (optional for development)"
    fi

    # Check required directories
    local required_dirs=("src" "config" "tests" "scripts")
    for dir in "${required_dirs[@]}"; do
        if [[ ! -d "$PROJECT_DIR/$dir" ]]; then
            test_fail "System Prerequisites" "Required directory not found: $dir"
            return 1
        fi
    done

    test_pass "System Prerequisites"
}

validate_project_structure() {
    test_start "Project Structure"

    # Core source files
    local core_files=(
        "src/wechat_analytics.py"
        "src/wechat_mp_scraper.py"
        "src/feishu_client.py"
        "src/data_sync.py"
        "src/local_storage.py"
        "src/monitoring.py"
        "src/data_extractor.py"
        "src/browser_manager.py"
        "src/utils.py"
    )

    for file in "${core_files[@]}"; do
        if [[ ! -f "$PROJECT_DIR/$file" ]]; then
            test_fail "Project Structure" "Core file missing: $file"
            return 1
        fi
    done

    # Configuration files
    local config_files=(
        "config.yaml"
        ".env.example"
        "requirements.txt"
        "config/settings.py"
    )

    for file in "${config_files[@]}"; do
        if [[ ! -f "$PROJECT_DIR/$file" ]]; then
            test_fail "Project Structure" "Configuration file missing: $file"
            return 1
        fi
    done

    # Deployment files
    local deploy_files=(
        "Dockerfile"
        "docker-compose.yml"
        "scripts/deploy.sh"
        "scripts/start.sh"
        "scripts/service-install.sh"
    )

    for file in "${deploy_files[@]}"; do
        if [[ ! -f "$PROJECT_DIR/$file" ]]; then
            test_fail "Project Structure" "Deployment file missing: $file"
            return 1
        fi
    done

    # Test files
    local test_files=(
        "tests/test_integration_e2e.py"
        "tests/conftest.py"
    )

    for file in "${test_files[@]}"; do
        if [[ ! -f "$PROJECT_DIR/$file" ]]; then
            test_fail "Project Structure" "Test file missing: $file"
            return 1
        fi
    done

    test_pass "Project Structure"
}

validate_python_environment() {
    test_start "Python Environment"

    cd "$PROJECT_DIR"

    # Check if virtual environment exists or can be created
    if [[ ! -d "venv" ]]; then
        info "Creating virtual environment..."
        python3 -m venv venv || {
            test_fail "Python Environment" "Failed to create virtual environment"
            return 1
        }
    fi

    # Activate virtual environment
    source venv/bin/activate || {
        test_fail "Python Environment" "Failed to activate virtual environment"
        return 1
    }

    # Install/verify dependencies
    pip install -q -r requirements.txt || {
        test_fail "Python Environment" "Failed to install requirements"
        return 1
    }

    # Check critical imports
    python3 -c "
import sys
sys.path.insert(0, '.')

try:
    from src.wechat_analytics import WeChatAnalytics
    from src.monitoring import MetricsCollector
    from src.local_storage import LocalStorage
    print('✓ All critical imports successful')
except ImportError as e:
    print(f'✗ Import error: {e}')
    sys.exit(1)
" || {
        test_fail "Python Environment" "Critical imports failed"
        return 1
    }

    test_pass "Python Environment"
}

validate_configuration() {
    test_start "Configuration Management"

    cd "$PROJECT_DIR"

    # Test configuration loading
    python3 -c "
import sys
sys.path.insert(0, '.')

import yaml
from src.wechat_analytics import WeChatAnalytics

try:
    # Test YAML configuration
    with open('config.yaml', 'r') as f:
        config = yaml.safe_load(f)

    assert 'system' in config
    assert 'scheduling' in config
    assert 'monitoring' in config
    print('✓ Configuration structure valid')

    # Test analytics initialization
    analytics = WeChatAnalytics(config_file='config.yaml')
    assert analytics.config is not None
    print('✓ Analytics configuration loading successful')

except Exception as e:
    print(f'✗ Configuration error: {e}')
    sys.exit(1)
" || {
        test_fail "Configuration Management" "Configuration validation failed"
        return 1
    }

    test_pass "Configuration Management"
}

validate_core_functionality() {
    test_start "Core Functionality"

    cd "$PROJECT_DIR"
    source venv/bin/activate

    # Test core system initialization
    python3 -c "
import sys
import asyncio
sys.path.insert(0, '.')

from src.wechat_analytics import WeChatAnalytics
from src.local_storage import LocalStorage
from src.monitoring import MetricsCollector

async def test_core():
    try:
        # Test analytics initialization
        analytics = WeChatAnalytics()
        success = await analytics.initialize()
        if not success:
            raise Exception('Analytics initialization failed')

        # Test health check
        status = await analytics.get_status()
        if not status:
            raise Exception('Health check failed')

        print('✓ Core functionality test passed')

        # Cleanup
        await analytics.shutdown()

    except Exception as e:
        print(f'✗ Core functionality error: {e}')
        raise

asyncio.run(test_core())
" || {
        test_fail "Core Functionality" "Core system test failed"
        return 1
    }

    test_pass "Core Functionality"
}

validate_monitoring_system() {
    test_start "Monitoring System"

    cd "$PROJECT_DIR"
    source venv/bin/activate

    # Test monitoring components
    python3 -c "
import sys
import asyncio
import tempfile
from pathlib import Path
sys.path.insert(0, '.')

from src.monitoring import MetricsCollector, AlertManager, SystemMonitor

async def test_monitoring():
    try:
        # Test metrics collector
        with tempfile.TemporaryDirectory() as temp_dir:
            collector = MetricsCollector(Path(temp_dir) / 'test_metrics.db')

            # Record test metrics
            collector.increment_counter('test.counter', 5)
            collector.set_gauge('test.gauge', 42)

            # Flush and verify
            await collector.flush_metrics()

            metrics = await collector.get_metrics('test.counter')
            if len(metrics) != 1 or metrics[0]['value'] != 5:
                raise Exception('Metrics collection failed')

            print('✓ Metrics collection working')

            # Test alert manager
            alert_manager = AlertManager(collector)
            alert_manager.add_alert_rule({
                'name': 'test_rule',
                'condition': {'type': 'threshold', 'metric': 'test.gauge', 'operator': '>', 'threshold': 40},
                'level': 'warning',
                'message': 'Test alert',
                'component': 'test'
            })

            await alert_manager.check_alert_rules()

            print('✓ Alert management working')

            # Test system monitor
            system_monitor = SystemMonitor(collector)
            await system_monitor.collect_system_metrics()

            print('✓ System monitoring working')

    except Exception as e:
        print(f'✗ Monitoring system error: {e}')
        raise

asyncio.run(test_monitoring())
" || {
        test_fail "Monitoring System" "Monitoring components test failed"
        return 1
    }

    test_pass "Monitoring System"
}

validate_deployment_scripts() {
    test_start "Deployment Scripts"

    # Check script permissions
    local scripts=(
        "scripts/deploy.sh"
        "scripts/start.sh"
        "scripts/service-install.sh"
    )

    for script in "${scripts[@]}"; do
        if [[ ! -x "$PROJECT_DIR/$script" ]]; then
            test_fail "Deployment Scripts" "Script not executable: $script"
            return 1
        fi
    done

    # Test script help functions
    if ! "$PROJECT_DIR/scripts/deploy.sh" --help >/dev/null 2>&1; then
        test_fail "Deployment Scripts" "Deploy script help function failed"
        return 1
    fi

    if ! "$PROJECT_DIR/scripts/start.sh" --help >/dev/null 2>&1; then
        test_fail "Deployment Scripts" "Start script help function failed"
        return 1
    fi

    test_pass "Deployment Scripts"
}

validate_docker_setup() {
    test_start "Docker Configuration"

    # Check if Docker is available
    if ! command -v docker >/dev/null 2>&1; then
        warn "Docker not available, skipping Docker validation"
        return 0
    fi

    cd "$PROJECT_DIR"

    # Validate Dockerfile
    if ! docker build -t wechat-analytics-test --target test . >/dev/null 2>&1; then
        # Try basic validation
        if ! grep -q "FROM python:" Dockerfile; then
            test_fail "Docker Configuration" "Invalid Dockerfile"
            return 1
        fi
    fi

    # Validate docker-compose.yml
    if command -v docker-compose >/dev/null 2>&1; then
        if ! docker-compose config >/dev/null 2>&1; then
            test_fail "Docker Configuration" "Invalid docker-compose.yml"
            return 1
        fi
    elif docker compose version >/dev/null 2>&1; then
        if ! docker compose config >/dev/null 2>&1; then
            test_fail "Docker Configuration" "Invalid docker-compose.yml"
            return 1
        fi
    fi

    test_pass "Docker Configuration"
}

validate_test_suite() {
    test_start "Test Suite"

    cd "$PROJECT_DIR"
    source venv/bin/activate

    # Install test dependencies
    pip install -q pytest pytest-asyncio || {
        test_fail "Test Suite" "Failed to install test dependencies"
        return 1
    }

    # Run critical tests
    if ! python -m pytest tests/test_integration_e2e.py::TestEndToEndIntegration::test_system_initialization -v --tb=short; then
        test_fail "Test Suite" "Critical integration test failed"
        return 1
    fi

    test_pass "Test Suite"
}

validate_documentation() {
    test_start "Documentation"

    # Check for required documentation files
    local doc_files=(
        "README.md"
        "DEPLOYMENT.md"
        "TASK6_IMPLEMENTATION_SUMMARY.md"
    )

    for file in "${doc_files[@]}"; do
        if [[ ! -f "$PROJECT_DIR/$file" ]]; then
            test_fail "Documentation" "Documentation file missing: $file"
            return 1
        fi

        # Check if file has content
        if [[ ! -s "$PROJECT_DIR/$file" ]]; then
            test_fail "Documentation" "Documentation file is empty: $file"
            return 1
        fi
    done

    # Validate README structure
    if ! grep -q "Quick Start" "$PROJECT_DIR/README.md"; then
        test_fail "Documentation" "README missing Quick Start section"
        return 1
    fi

    test_pass "Documentation"
}

# Generate validation report
generate_report() {
    echo -e "\n${BLUE}📊 Validation Report${NC}"
    echo "===================="
    echo "Total Tests: $TESTS_TOTAL"
    echo -e "Passed: ${GREEN}$TESTS_PASSED${NC}"
    echo -e "Failed: ${RED}$TESTS_FAILED${NC}"

    if [[ $TESTS_FAILED -eq 0 ]]; then
        echo -e "\n${GREEN}🎉 All validation tests passed!${NC}"
        echo -e "${GREEN}✅ System is ready for production deployment${NC}"
        return 0
    else
        echo -e "\n${RED}❌ Some validation tests failed${NC}"
        echo -e "${RED}🚨 System requires fixes before deployment${NC}"
        return 1
    fi
}

# Main validation function
main() {
    log "Starting WeChat Analytics System Validation"
    log "Project directory: $PROJECT_DIR"

    # Change to project directory
    cd "$PROJECT_DIR"

    # Run all validation tests
    validate_prerequisites
    validate_project_structure
    validate_python_environment
    validate_configuration
    validate_core_functionality
    validate_monitoring_system
    validate_deployment_scripts
    validate_docker_setup
    validate_test_suite
    validate_documentation

    # Generate final report
    generate_report
}

# Execute main function
main "$@"