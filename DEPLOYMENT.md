# WeChat Analytics System - Production Deployment Guide

## Overview

This guide provides comprehensive instructions for deploying the WeChat Official Account Analytics System in production environments. The system supports multiple deployment methods including Docker, systemd service, and manual installation.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Quick Start](#quick-start)
3. [Deployment Methods](#deployment-methods)
4. [Configuration](#configuration)
5. [Security Considerations](#security-considerations)
6. [Monitoring and Maintenance](#monitoring-and-maintenance)
7. [Troubleshooting](#troubleshooting)
8. [Backup and Recovery](#backup-and-recovery)

## Prerequisites

### System Requirements

**Minimum Requirements:**
- OS: Ubuntu 20.04+ / CentOS 8+ / RHEL 8+ / macOS 11+
- CPU: 2 cores
- RAM: 2GB
- Disk: 10GB free space
- Network: Stable internet connection

**Recommended for Production:**
- OS: Ubuntu 22.04 LTS
- CPU: 4 cores
- RAM: 8GB
- Disk: 50GB SSD
- Network: High-bandwidth connection

### Software Dependencies

**Required:**
- Python 3.9+
- Docker 20.10+ (for Docker deployment)
- Docker Compose 2.0+ (for Docker deployment)

**Optional:**
- systemd (for service deployment)
- nginx (for reverse proxy)
- PostgreSQL (for external database)

### Account Requirements

**Feishu (Lark) Integration:**
- Feishu App ID and Secret
- Appropriate permissions for multi-dimensional tables

**WeChat Official Account:**
- Access to WeChat Official Account backend
- Admin permissions for data extraction

## Quick Start

### 1. Clone and Setup

```bash
# Clone the repository
git clone <repository-url>
cd WeChatOfficialAccount

# Copy environment configuration
cp .env.example .env

# Edit configuration with your credentials
nano .env
```

### 2. Configure Environment

Edit `.env` file with your settings:

```bash
# Feishu Integration
FEISHU_APP_ID=your_app_id_here
FEISHU_APP_SECRET=your_app_secret_here

# Browser Configuration
HEADLESS=true
LOG_LEVEL=INFO

# Optional: Custom settings
FEISHU_SYNC_INTERVAL=3600
WECHAT_TIMEOUT=30
```

### 3. Deploy with Docker (Recommended)

```bash
# Deploy the system
./scripts/deploy.sh deploy

# Check status
./scripts/deploy.sh status

# View logs
./scripts/deploy.sh logs
```

### 4. Verify Installation

```bash
# Check system health
./scripts/deploy.sh health

# Run manual data collection test
docker exec wechat-analytics python -m src.wechat_analytics --manual-collection 1
```

## Deployment Methods

### Method 1: Docker Deployment (Recommended)

**Advantages:**
- Isolated environment
- Easy scaling
- Consistent deployment
- Built-in health checks

**Commands:**

```bash
# Build and deploy
./scripts/deploy.sh deploy

# Start services
./scripts/deploy.sh up

# Stop services
./scripts/deploy.sh down

# Update system
./scripts/deploy.sh update

# Create backup
./scripts/deploy.sh backup

# View status
./scripts/deploy.sh status
```

**Directory Structure:**
```
/opt/wechat-analytics/
├── data/           # Application data
├── logs/           # Log files
├── backups/        # Backup files
└── config.yaml     # Configuration
```

### Method 2: Systemd Service Deployment

**Advantages:**
- Native OS integration
- Automatic startup
- System-level monitoring
- Resource control

**Installation:**

```bash
# Install as system service
sudo ./scripts/service-install.sh install

# Start service
sudo systemctl start wechat-analytics

# Enable auto-start
sudo systemctl enable wechat-analytics

# Check status
sudo systemctl status wechat-analytics

# View logs
sudo journalctl -u wechat-analytics -f
```

**Management Commands:**

```bash
# Service management
sudo ./scripts/service-install.sh start
sudo ./scripts/service-install.sh stop
sudo ./scripts/service-install.sh restart
sudo ./scripts/service-install.sh status

# Update service
sudo ./scripts/service-install.sh update

# Uninstall service
sudo ./scripts/service-install.sh uninstall
```

### Method 3: Manual Installation

**Setup:**

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers
playwright install chromium

# Run system
./scripts/start.sh daemon
```

**Manual Commands:**

```bash
# Start daemon
./scripts/start.sh daemon

# Run data collection
./scripts/start.sh manual-collection 7

# Check status
./scripts/start.sh status

# Run tests
./scripts/start.sh test
```

## Configuration

### Configuration Files

#### 1. Environment Variables (`.env`)

```bash
# WeChat Configuration
WECHAT_LOGIN_URL=https://wx.qq.com/
WECHAT_MP_LOGIN_URL=https://mp.weixin.qq.com/
WECHAT_TIMEOUT=30

# Browser Settings
HEADLESS=true
BROWSER_TYPE=chromium
STEALTH_MODE=true

# Feishu Integration
FEISHU_APP_ID=your_app_id
FEISHU_APP_SECRET=your_app_secret
FEISHU_AUTO_SYNC=true
FEISHU_SYNC_INTERVAL=3600

# Logging
LOG_LEVEL=INFO
LOG_FILE=logs/app.log
```

#### 2. Application Configuration (`config.yaml`)

```yaml
# System Configuration
system:
  name: "WeChat Analytics System"
  environment: "production"

# Scheduling
scheduling:
  enabled: true
  data_collection_cron: "0 9 * * *"  # Daily at 9 AM
  health_check_interval: 300
  sync_interval: 3600

# Monitoring
monitoring:
  enabled: true
  alert_on_failure: true
  metrics_retention_days: 30

# Data Collection
data_collection:
  days_back_default: 1
  max_days_back: 30
  include_analytics: true

# Storage
storage:
  backup_enabled: true
  backup_interval_hours: 24
  retention_policy:
    enabled: false
    keep_days: 365
```

### Feishu App Configuration

1. **Create Feishu App:**
   - Go to [Feishu Open Platform](https://open.feishu.cn/)
   - Create new app
   - Note App ID and App Secret

2. **Configure Permissions:**
   - Enable "Multi-dimensional Table" permissions
   - Add scopes: `bitable:app`, `bitable:record`

3. **Get Credentials:**
   ```bash
   # Add to .env file
   FEISHU_APP_ID=cli_xxxxxxxxx
   FEISHU_APP_SECRET=xxxxxxxxxxxxxxxxx
   ```

### Environment-Specific Configurations

#### Development Environment

```yaml
# config.yaml for development
system:
  environment: "development"

scheduling:
  enabled: false  # Disable automated scheduling

monitoring:
  enabled: true
  alert_on_failure: false

browser:
  headless: false  # Show browser for debugging
  stealth_mode: false
```

#### Production Environment

```yaml
# config.yaml for production
system:
  environment: "production"

scheduling:
  enabled: true
  data_collection_cron: "0 9 * * *"

monitoring:
  enabled: true
  alert_on_failure: true

security:
  encrypt_stored_tokens: true
  audit_log_enabled: true

performance:
  max_memory_usage_mb: 2048
  cache_enabled: true
```

## Security Considerations

### 1. Access Control

```bash
# Create dedicated user
sudo useradd --system --home /opt/wechat-analytics wechat

# Set proper permissions
sudo chown -R wechat:wechat /opt/wechat-analytics
sudo chmod -R 750 /opt/wechat-analytics
```

### 2. Environment Variables Security

```bash
# Secure .env file
chmod 600 .env
chown wechat:wechat .env
```

### 3. Network Security

```bash
# Firewall configuration (example)
sudo ufw allow 22/tcp      # SSH
sudo ufw deny 8000/tcp     # Block direct app access
sudo ufw enable
```

### 4. Container Security

```yaml
# docker-compose.yml security settings
services:
  wechat-analytics:
    security_opt:
      - no-new-privileges:true
    read_only: true
    user: "1000:1000"
```

### 5. Data Encryption

```yaml
# config.yaml security settings
security:
  encrypt_stored_tokens: true
  log_sensitive_data: false
  api_rate_limiting: true
```

## Monitoring and Maintenance

### Health Monitoring

#### Built-in Health Checks

```bash
# Check system health
python -m src.wechat_analytics --status

# Docker health check
docker exec wechat-analytics python -m src.wechat_analytics --status

# Service health check
./scripts/deploy.sh health
```

#### Custom Monitoring Script

```bash
#!/bin/bash
# health-monitor.sh

# Check if service is running
if systemctl is-active --quiet wechat-analytics; then
    echo "✓ Service is running"
else
    echo "✗ Service is not running"
    systemctl restart wechat-analytics
fi

# Check log for errors
if tail -n 100 /opt/wechat-analytics/logs/app.log | grep -q ERROR; then
    echo "⚠ Recent errors found in logs"
fi

# Check disk space
DISK_USAGE=$(df /opt/wechat-analytics | awk 'NR==2 {print $5}' | sed 's/%//')
if [ $DISK_USAGE -gt 80 ]; then
    echo "⚠ Disk usage high: ${DISK_USAGE}%"
fi
```

### Log Management

#### Log Rotation

```bash
# /etc/logrotate.d/wechat-analytics
/opt/wechat-analytics/logs/*.log {
    daily
    missingok
    rotate 30
    compress
    delaycompress
    notifempty
    copytruncate
    su wechat wechat
}
```

#### Log Analysis

```bash
# View recent errors
tail -f /opt/wechat-analytics/logs/app.log | grep ERROR

# Monitor application logs
journalctl -u wechat-analytics -f

# Search for specific patterns
grep "data collection" /opt/wechat-analytics/logs/app.log
```

### Performance Monitoring

#### System Metrics

```bash
# Monitor resource usage
docker stats wechat-analytics

# Check system performance
htop
iotop
```

#### Application Metrics

The system includes built-in metrics collection:

- CPU and memory usage
- Data collection performance
- Error rates and recovery times
- Feishu sync success rates

### Automated Maintenance

#### Cron Jobs

```bash
# Add to crontab
# Daily health check
0 1 * * * /opt/wechat-analytics/scripts/health-monitor.sh

# Weekly backup
0 2 * * 0 /opt/wechat-analytics/scripts/deploy.sh backup

# Monthly cleanup
0 3 1 * * /opt/wechat-analytics/scripts/deploy.sh clean
```

## Troubleshooting

### Common Issues

#### 1. Login Failures

**Symptoms:**
- "Failed to login to WeChat MP"
- QR code not appearing

**Solutions:**
```bash
# Check browser configuration
grep HEADLESS .env

# Try with visible browser for debugging
export HEADLESS=false
./scripts/start.sh manual-collection 1

# Verify network connectivity
curl -I https://mp.weixin.qq.com/
```

#### 2. Feishu Sync Errors

**Symptoms:**
- "Feishu integration failed"
- Sync timeout errors

**Solutions:**
```bash
# Verify credentials
python -c "
from src.feishu_client import FeishuClient
client = FeishuClient('$FEISHU_APP_ID', '$FEISHU_APP_SECRET')
print('Token:', client.get_tenant_access_token())
"

# Test connectivity
curl -X POST https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal
```

#### 3. Memory Issues

**Symptoms:**
- Process killed (OOM)
- High memory usage

**Solutions:**
```bash
# Monitor memory usage
docker stats wechat-analytics

# Adjust memory limits
# In docker-compose.yml:
deploy:
  resources:
    limits:
      memory: 4G
```

#### 4. Database Corruption

**Symptoms:**
- SQLite database errors
- Data inconsistency

**Solutions:**
```bash
# Check database integrity
sqlite3 data/analytics.db "PRAGMA integrity_check;"

# Restore from backup
./scripts/deploy.sh restore backups/latest-backup.tar.gz

# Recreate database
rm data/analytics.db
python -c "from src.local_storage import LocalStorage; import asyncio; asyncio.run(LocalStorage().initialize())"
```

### Debug Mode

#### Enable Debug Logging

```bash
# Set debug level
export LOG_LEVEL=DEBUG

# Run with verbose output
./scripts/start.sh -d manual-collection 1
```

#### Browser Debugging

```bash
# Run with visible browser
export HEADLESS=false
export STEALTH_MODE=false

# Enable screenshot capture
export DEBUG_SCREENSHOTS=true
```

### Getting Help

#### Log Collection

```bash
# Collect system information
./scripts/deploy.sh status > system-info.txt

# Collect logs
tar -czf logs-$(date +%Y%m%d).tar.gz logs/

# Collect configuration
cp config.yaml config-backup.yaml
```

#### Support Information

When reporting issues, include:

1. System information (OS, Python version)
2. Configuration files (with sensitive data removed)
3. Recent log files
4. Steps to reproduce the issue
5. Expected vs actual behavior

## Backup and Recovery

### Automated Backups

#### Daily Backup

```bash
# Automated backup script
./scripts/deploy.sh backup

# Backup includes:
# - Application data
# - Configuration files
# - Database files
# - Log files (recent)
```

#### Backup Retention

```bash
# Keep backups for 30 days
find /opt/wechat-analytics/backups -name "*.tar.gz" -mtime +30 -delete
```

### Manual Backup

```bash
# Create manual backup
BACKUP_NAME="manual-backup-$(date +%Y%m%d-%H%M%S)"
tar -czf "$BACKUP_NAME.tar.gz" \
    data/ logs/ config.yaml .env

# Upload to remote storage
rsync -av "$BACKUP_NAME.tar.gz" user@backup-server:/backups/
```

### Recovery Procedures

#### Complete System Recovery

```bash
# Stop services
./scripts/deploy.sh down

# Restore from backup
./scripts/deploy.sh restore backups/backup-20240115-120000.tar.gz

# Verify restoration
./scripts/deploy.sh health
```

#### Partial Recovery

```bash
# Restore only data directory
tar -xzf backup.tar.gz data/
chown -R wechat:wechat data/

# Restore configuration
tar -xzf backup.tar.gz config.yaml
```

### Disaster Recovery

#### Multi-Region Setup

For critical deployments, consider:

1. **Primary-Secondary Setup:**
   - Primary: Active data collection
   - Secondary: Standby with data replication

2. **Database Replication:**
   - Real-time data synchronization
   - Automatic failover capabilities

3. **Configuration Management:**
   - Version-controlled configurations
   - Automated deployment pipelines

## Performance Optimization

### Resource Optimization

#### Memory Management

```yaml
# config.yaml
performance:
  max_memory_usage_mb: 2048
  cache_enabled: true
  cache_ttl_seconds: 3600
```

#### CPU Optimization

```yaml
# config.yaml
performance:
  max_cpu_usage_percent: 80
  async_operations: true
  batch_processing: true
```

### Database Optimization

#### SQLite Tuning

```sql
-- Database optimization
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA cache_size = 10000;
PRAGMA temp_store = memory;
```

#### Index Management

```sql
-- Create performance indexes
CREATE INDEX IF NOT EXISTS idx_articles_date ON articles(date);
CREATE INDEX IF NOT EXISTS idx_articles_sync_status ON articles(sync_status);
```

### Network Optimization

```yaml
# config.yaml
performance:
  connection_pool_size: 10
  connection_timeout: 30
  batch_size: 100
```

## Scaling Considerations

### Horizontal Scaling

For large-scale deployments:

1. **Load Balancing:**
   - Multiple instances behind load balancer
   - Shared database backend
   - Session affinity for login state

2. **Microservices Architecture:**
   - Separate data collection service
   - Dedicated sync service
   - Independent monitoring service

3. **Container Orchestration:**
   - Kubernetes deployment
   - Auto-scaling based on metrics
   - Rolling updates

### Monitoring at Scale

```yaml
# prometheus configuration
monitoring:
  prometheus:
    enabled: true
    metrics_port: 9090
  grafana:
    enabled: true
    dashboard_port: 3000
```

## Legal and Compliance

### Data Privacy

1. **Data Minimization:**
   - Collect only necessary data
   - Regular data cleanup
   - User consent management

2. **Data Security:**
   - Encryption at rest and in transit
   - Access control and audit logs
   - Regular security assessments

3. **Compliance:**
   - GDPR compliance for EU users
   - Local data protection laws
   - Regular compliance audits

### Terms of Service

Ensure compliance with:
- WeChat Official Account Terms of Service
- Feishu API Terms of Service
- Local data protection regulations

---

**Note:** This deployment guide is comprehensive but should be adapted to your specific environment and requirements. Always test deployments in a staging environment before production rollout.