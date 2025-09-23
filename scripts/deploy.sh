#!/bin/bash
set -e

# WeChat Analytics Deployment Script
# Handles building, deploying, and managing the WeChat Analytics system

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Script configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
COMPOSE_FILE="$PROJECT_DIR/docker-compose.yml"
ENV_FILE="$PROJECT_DIR/.env"

# Default values
DEFAULT_ENV="production"
DEFAULT_ACTION="deploy"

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
WeChat Analytics Deployment Script

Usage: $0 [OPTIONS] ACTION

ACTIONS:
    deploy              Deploy the application (build + up)
    build               Build Docker images
    up                  Start services
    down                Stop services
    restart             Restart services
    logs                Show service logs
    status              Show service status
    health              Show health status
    backup              Create data backup
    restore             Restore from backup
    update              Update to latest version
    clean               Clean up unused resources
    shell               Open shell in container

OPTIONS:
    -e, --env ENV       Environment (development|production) [default: production]
    -f, --file FILE     Docker compose file [default: docker-compose.yml]
    -h, --help          Show this help message

EXAMPLES:
    $0 deploy                   # Deploy in production mode
    $0 -e development up        # Start in development mode
    $0 logs                     # Show application logs
    $0 health                   # Check system health
    $0 backup                   # Create data backup

EOF
}

# Parse command line arguments
parse_args() {
    ENVIRONMENT="$DEFAULT_ENV"
    ACTION="$DEFAULT_ACTION"

    while [[ $# -gt 0 ]]; do
        case $1 in
            -e|--env)
                ENVIRONMENT="$2"
                shift 2
                ;;
            -f|--file)
                COMPOSE_FILE="$2"
                shift 2
                ;;
            -h|--help)
                show_help
                exit 0
                ;;
            -*)
                error "Unknown option: $1"
                show_help
                exit 1
                ;;
            *)
                ACTION="$1"
                shift
                ;;
        esac
    done

    # Validate environment
    if [[ ! "$ENVIRONMENT" =~ ^(development|production)$ ]]; then
        error "Invalid environment: $ENVIRONMENT"
        error "Valid environments: development, production"
        exit 1
    fi
}

# Check prerequisites
check_prerequisites() {
    log "Checking prerequisites..."

    # Check Docker
    if ! command -v docker >/dev/null 2>&1; then
        error "Docker is not installed"
        exit 1
    fi

    # Check Docker Compose
    if ! command -v docker-compose >/dev/null 2>&1 && ! docker compose version >/dev/null 2>&1; then
        error "Docker Compose is not installed"
        exit 1
    fi

    # Check if Docker daemon is running
    if ! docker info >/dev/null 2>&1; then
        error "Docker daemon is not running"
        exit 1
    fi

    log "Prerequisites check completed"
}

# Setup environment
setup_environment() {
    log "Setting up environment for: $ENVIRONMENT"

    # Create necessary directories
    mkdir -p "$PROJECT_DIR"/{data,logs,backups}

    # Check if .env file exists
    if [[ ! -f "$ENV_FILE" ]]; then
        if [[ -f "$PROJECT_DIR/.env.example" ]]; then
            cp "$PROJECT_DIR/.env.example" "$ENV_FILE"
            warn ".env file created from .env.example"
            warn "Please edit .env file with your configuration"
        else
            error ".env file not found and no .env.example available"
            exit 1
        fi
    fi

    # Source environment variables
    if [[ -f "$ENV_FILE" ]]; then
        set -a
        source "$ENV_FILE"
        set +a
        log "Environment variables loaded from .env"
    fi

    # Validate required environment variables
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
        warn "Missing required environment variables: ${missing_vars[*]}"
        warn "Feishu integration will be disabled"
    fi
}

# Get Docker Compose command
get_compose_cmd() {
    if command -v docker-compose >/dev/null 2>&1; then
        echo "docker-compose"
    else
        echo "docker compose"
    fi
}

# Build images
build_images() {
    log "Building Docker images..."

    local compose_cmd
    compose_cmd=$(get_compose_cmd)

    $compose_cmd -f "$COMPOSE_FILE" build --no-cache

    log "Docker images built successfully"
}

# Deploy application
deploy() {
    log "Deploying WeChat Analytics system..."

    build_images

    local compose_cmd
    compose_cmd=$(get_compose_cmd)

    # Stop existing services
    $compose_cmd -f "$COMPOSE_FILE" down --remove-orphans

    # Start services
    $compose_cmd -f "$COMPOSE_FILE" up -d

    # Wait for services to be healthy
    log "Waiting for services to be healthy..."
    local max_wait=120
    local wait_time=0

    while [[ $wait_time -lt $max_wait ]]; do
        if $compose_cmd -f "$COMPOSE_FILE" ps | grep -q "healthy"; then
            break
        fi

        sleep 5
        wait_time=$((wait_time + 5))
        info "Waiting... ($wait_time/$max_wait seconds)"
    done

    if [[ $wait_time -ge $max_wait ]]; then
        warn "Services may not be fully healthy yet"
    fi

    show_status
    log "Deployment completed"
}

# Start services
start_services() {
    log "Starting services..."

    local compose_cmd
    compose_cmd=$(get_compose_cmd)

    $compose_cmd -f "$COMPOSE_FILE" up -d

    log "Services started"
}

# Stop services
stop_services() {
    log "Stopping services..."

    local compose_cmd
    compose_cmd=$(get_compose_cmd)

    $compose_cmd -f "$COMPOSE_FILE" down

    log "Services stopped"
}

# Restart services
restart_services() {
    log "Restarting services..."

    stop_services
    start_services

    log "Services restarted"
}

# Show logs
show_logs() {
    local compose_cmd
    compose_cmd=$(get_compose_cmd)

    $compose_cmd -f "$COMPOSE_FILE" logs -f --tail=100
}

# Show status
show_status() {
    log "Service status:"

    local compose_cmd
    compose_cmd=$(get_compose_cmd)

    $compose_cmd -f "$COMPOSE_FILE" ps

    echo
    log "Container resource usage:"
    docker stats --no-stream --format "table {{.Container}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.NetIO}}\t{{.BlockIO}}"
}

# Check health
check_health() {
    log "Checking system health..."

    local compose_cmd
    compose_cmd=$(get_compose_cmd)

    # Check if services are running
    if ! $compose_cmd -f "$COMPOSE_FILE" ps | grep -q "Up"; then
        error "Services are not running"
        return 1
    fi

    # Get health status from application
    if docker exec wechat-analytics python -m src.wechat_analytics --status --config config.yaml; then
        log "Health check passed"
    else
        error "Health check failed"
        return 1
    fi
}

# Create backup
create_backup() {
    log "Creating backup..."

    local backup_dir="$PROJECT_DIR/backups"
    local backup_name="wechat-analytics-backup-$(date +%Y%m%d-%H%M%S)"
    local backup_path="$backup_dir/$backup_name"

    mkdir -p "$backup_path"

    # Backup data directory
    if [[ -d "$PROJECT_DIR/data" ]]; then
        cp -r "$PROJECT_DIR/data" "$backup_path/"
        log "Data directory backed up"
    fi

    # Backup configuration
    if [[ -f "$PROJECT_DIR/config.yaml" ]]; then
        cp "$PROJECT_DIR/config.yaml" "$backup_path/"
    fi

    if [[ -f "$ENV_FILE" ]]; then
        cp "$ENV_FILE" "$backup_path/.env.backup"
    fi

    # Create backup info
    cat > "$backup_path/backup-info.txt" << EOF
Backup created: $(date)
Environment: $ENVIRONMENT
Git commit: $(git rev-parse HEAD 2>/dev/null || echo "unknown")
Docker images:
$(docker images --format "{{.Repository}}:{{.Tag}} {{.ID}}" | grep wechat-analytics || echo "No images found")
EOF

    # Compress backup
    cd "$backup_dir"
    tar -czf "$backup_name.tar.gz" "$backup_name"
    rm -rf "$backup_name"

    log "Backup created: $backup_dir/$backup_name.tar.gz"
}

# Restore from backup
restore_backup() {
    local backup_file="$1"

    if [[ -z "$backup_file" ]]; then
        error "Backup file not specified"
        error "Usage: $0 restore <backup-file>"
        exit 1
    fi

    if [[ ! -f "$backup_file" ]]; then
        error "Backup file not found: $backup_file"
        exit 1
    fi

    log "Restoring from backup: $backup_file"

    # Stop services
    stop_services

    # Extract backup
    local backup_dir="$PROJECT_DIR/backups"
    local restore_dir="$backup_dir/restore-$(date +%Y%m%d-%H%M%S)"
    mkdir -p "$restore_dir"

    cd "$restore_dir"
    tar -xzf "$backup_file"

    # Find extracted directory
    local extracted_dir
    extracted_dir=$(ls -1 | head -n1)

    if [[ ! -d "$extracted_dir" ]]; then
        error "Invalid backup file format"
        exit 1
    fi

    # Restore data
    if [[ -d "$extracted_dir/data" ]]; then
        rm -rf "$PROJECT_DIR/data"
        cp -r "$extracted_dir/data" "$PROJECT_DIR/"
        log "Data restored"
    fi

    # Restore configuration
    if [[ -f "$extracted_dir/config.yaml" ]]; then
        cp "$extracted_dir/config.yaml" "$PROJECT_DIR/"
        log "Configuration restored"
    fi

    # Clean up
    rm -rf "$restore_dir"

    # Start services
    start_services

    log "Restore completed"
}

# Update system
update_system() {
    log "Updating system..."

    # Pull latest code (if git repository)
    if [[ -d "$PROJECT_DIR/.git" ]]; then
        cd "$PROJECT_DIR"
        git pull origin main || warn "Failed to pull latest code"
    fi

    # Rebuild and redeploy
    deploy

    log "Update completed"
}

# Clean up unused resources
cleanup() {
    log "Cleaning up unused resources..."

    # Remove unused Docker images
    docker image prune -f

    # Remove unused volumes
    docker volume prune -f

    # Remove old log files
    find "$PROJECT_DIR/logs" -name "*.log" -mtime +30 -delete 2>/dev/null || true

    # Remove old backups
    find "$PROJECT_DIR/backups" -name "*.tar.gz" -mtime +90 -delete 2>/dev/null || true

    log "Cleanup completed"
}

# Open shell in container
open_shell() {
    log "Opening shell in container..."

    if ! docker ps --format "{{.Names}}" | grep -q "wechat-analytics"; then
        error "Container is not running"
        exit 1
    fi

    docker exec -it wechat-analytics /bin/bash
}

# Main execution
main() {
    # Change to project directory
    cd "$PROJECT_DIR"

    # Setup
    check_prerequisites
    setup_environment

    # Execute action
    case "$ACTION" in
        deploy)
            deploy
            ;;
        build)
            build_images
            ;;
        up|start)
            start_services
            ;;
        down|stop)
            stop_services
            ;;
        restart)
            restart_services
            ;;
        logs)
            show_logs
            ;;
        status)
            show_status
            ;;
        health)
            check_health
            ;;
        backup)
            create_backup
            ;;
        restore)
            restore_backup "$2"
            ;;
        update)
            update_system
            ;;
        clean|cleanup)
            cleanup
            ;;
        shell)
            open_shell
            ;;
        *)
            error "Unknown action: $ACTION"
            show_help
            exit 1
            ;;
    esac
}

# Parse arguments and run main function
parse_args "$@"
main "$@"