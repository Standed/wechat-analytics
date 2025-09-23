"""
Comprehensive monitoring and metrics collection system
Provides real-time system monitoring, performance metrics, and alerting capabilities
"""
import asyncio
import json
import time
import sqlite3
from typing import Dict, List, Optional, Any, Callable, Union
from datetime import datetime, timedelta
from pathlib import Path
from dataclasses import dataclass, asdict
from enum import Enum
import psutil
from loguru import logger

from config.settings import DataConfig, LoggingConfig


class MetricType(Enum):
    """Types of metrics that can be collected"""
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    TIMER = "timer"


class AlertLevel(Enum):
    """Alert severity levels"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class Metric:
    """Single metric data point"""
    name: str
    value: Union[int, float]
    metric_type: MetricType
    timestamp: datetime
    labels: Optional[Dict[str, str]] = None
    description: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert metric to dictionary"""
        data = asdict(self)
        data['timestamp'] = self.timestamp.isoformat()
        data['metric_type'] = self.metric_type.value
        return data


@dataclass
class Alert:
    """System alert"""
    id: str
    level: AlertLevel
    message: str
    component: str
    timestamp: datetime
    acknowledged: bool = False
    resolved: bool = False
    metadata: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert alert to dictionary"""
        data = asdict(self)
        data['timestamp'] = self.timestamp.isoformat()
        data['level'] = self.level.value
        return data


class MetricsCollector:
    """Collects and stores system metrics"""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or DataConfig.DATA_DIR / "metrics.db"
        self.metrics_buffer: List[Metric] = []
        self.alerts_buffer: List[Alert] = []
        self.buffer_size = 1000
        self.last_flush = datetime.now()
        self.flush_interval = 60  # seconds

        # Performance counters
        self.counters: Dict[str, int] = {}
        self.gauges: Dict[str, float] = {}
        self.timers: Dict[str, List[float]] = {}

        self._initialize_database()

    def _initialize_database(self):
        """Initialize metrics database"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                # Metrics table
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS metrics (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        value REAL NOT NULL,
                        metric_type TEXT NOT NULL,
                        timestamp TEXT NOT NULL,
                        labels TEXT,
                        description TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Alerts table
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS alerts (
                        id TEXT PRIMARY KEY,
                        level TEXT NOT NULL,
                        message TEXT NOT NULL,
                        component TEXT NOT NULL,
                        timestamp TEXT NOT NULL,
                        acknowledged BOOLEAN DEFAULT FALSE,
                        resolved BOOLEAN DEFAULT FALSE,
                        metadata TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Create indexes for better performance
                conn.execute("CREATE INDEX IF NOT EXISTS idx_metrics_name_timestamp ON metrics (name, timestamp)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_alerts_level_timestamp ON alerts (level, timestamp)")

                conn.commit()
                logger.debug("Metrics database initialized")

        except Exception as e:
            logger.error(f"Failed to initialize metrics database: {e}")
            raise

    def record_metric(self, name: str, value: Union[int, float],
                     metric_type: MetricType, labels: Optional[Dict[str, str]] = None,
                     description: Optional[str] = None):
        """Record a single metric"""
        metric = Metric(
            name=name,
            value=value,
            metric_type=metric_type,
            timestamp=datetime.now(),
            labels=labels,
            description=description
        )

        self.metrics_buffer.append(metric)

        # Update in-memory counters
        if metric_type == MetricType.COUNTER:
            self.counters[name] = self.counters.get(name, 0) + value
        elif metric_type == MetricType.GAUGE:
            self.gauges[name] = value
        elif metric_type == MetricType.TIMER:
            if name not in self.timers:
                self.timers[name] = []
            self.timers[name].append(value)
            # Keep only last 1000 timing measurements
            if len(self.timers[name]) > 1000:
                self.timers[name] = self.timers[name][-1000:]

        # Auto-flush if buffer is full
        if len(self.metrics_buffer) >= self.buffer_size:
            asyncio.create_task(self.flush_metrics())

    def increment_counter(self, name: str, value: int = 1,
                         labels: Optional[Dict[str, str]] = None):
        """Increment a counter metric"""
        self.record_metric(name, value, MetricType.COUNTER, labels)

    def set_gauge(self, name: str, value: Union[int, float],
                  labels: Optional[Dict[str, str]] = None):
        """Set a gauge metric value"""
        self.record_metric(name, value, MetricType.GAUGE, labels)

    def record_timer(self, name: str, duration: float,
                    labels: Optional[Dict[str, str]] = None):
        """Record a timing measurement"""
        self.record_metric(name, duration, MetricType.TIMER, labels)

    def timer_context(self, name: str, labels: Optional[Dict[str, str]] = None):
        """Context manager for timing operations"""
        return TimerContext(self, name, labels)

    async def flush_metrics(self):
        """Flush buffered metrics to database"""
        if not self.metrics_buffer:
            return

        try:
            with sqlite3.connect(self.db_path) as conn:
                metrics_data = []
                for metric in self.metrics_buffer:
                    metrics_data.append((
                        metric.name,
                        metric.value,
                        metric.metric_type.value,
                        metric.timestamp.isoformat(),
                        json.dumps(metric.labels) if metric.labels else None,
                        metric.description
                    ))

                conn.executemany("""
                    INSERT INTO metrics (name, value, metric_type, timestamp, labels, description)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, metrics_data)

                conn.commit()
                logger.debug(f"Flushed {len(self.metrics_buffer)} metrics to database")

            self.metrics_buffer.clear()
            self.last_flush = datetime.now()

        except Exception as e:
            logger.error(f"Failed to flush metrics: {e}")

    async def get_metrics(self, name: Optional[str] = None,
                         start_time: Optional[datetime] = None,
                         end_time: Optional[datetime] = None,
                         limit: int = 1000) -> List[Dict[str, Any]]:
        """Retrieve metrics from database"""
        try:
            query = "SELECT * FROM metrics WHERE 1=1"
            params = []

            if name:
                query += " AND name = ?"
                params.append(name)

            if start_time:
                query += " AND timestamp >= ?"
                params.append(start_time.isoformat())

            if end_time:
                query += " AND timestamp <= ?"
                params.append(end_time.isoformat())

            query += " ORDER BY timestamp DESC LIMIT ?"
            params.append(limit)

            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(query, params)
                rows = cursor.fetchall()

                metrics = []
                for row in rows:
                    metric_data = dict(row)
                    if metric_data['labels']:
                        metric_data['labels'] = json.loads(metric_data['labels'])
                    metrics.append(metric_data)

                return metrics

        except Exception as e:
            logger.error(f"Failed to retrieve metrics: {e}")
            return []

    async def get_metric_summary(self, name: str,
                               start_time: Optional[datetime] = None,
                               end_time: Optional[datetime] = None) -> Dict[str, Any]:
        """Get summary statistics for a metric"""
        metrics = await self.get_metrics(name, start_time, end_time)

        if not metrics:
            return {'count': 0}

        values = [m['value'] for m in metrics]

        summary = {
            'count': len(values),
            'min': min(values),
            'max': max(values),
            'avg': sum(values) / len(values),
            'first_timestamp': metrics[-1]['timestamp'],
            'last_timestamp': metrics[0]['timestamp']
        }

        # Add percentiles for timer metrics
        if metrics[0]['metric_type'] == MetricType.TIMER.value:
            sorted_values = sorted(values)
            n = len(sorted_values)
            summary.update({
                'p50': sorted_values[int(n * 0.5)],
                'p95': sorted_values[int(n * 0.95)],
                'p99': sorted_values[int(n * 0.99)]
            })

        return summary

    async def cleanup_old_metrics(self, retention_days: int = 30):
        """Remove old metrics beyond retention period"""
        cutoff_date = datetime.now() - timedelta(days=retention_days)

        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    "DELETE FROM metrics WHERE timestamp < ?",
                    (cutoff_date.isoformat(),)
                )
                deleted_count = cursor.rowcount
                conn.commit()

                logger.info(f"Cleaned up {deleted_count} old metrics")
                return deleted_count

        except Exception as e:
            logger.error(f"Failed to cleanup old metrics: {e}")
            return 0


class TimerContext:
    """Context manager for timing operations"""

    def __init__(self, collector: MetricsCollector, name: str,
                 labels: Optional[Dict[str, str]] = None):
        self.collector = collector
        self.name = name
        self.labels = labels
        self.start_time = 0

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time
        self.collector.record_timer(self.name, duration, self.labels)


class AlertManager:
    """Manages system alerts and notifications"""

    def __init__(self, metrics_collector: MetricsCollector):
        self.metrics_collector = metrics_collector
        self.alert_rules: List[Dict[str, Any]] = []
        self.active_alerts: Dict[str, Alert] = {}
        self.notification_handlers: List[Callable] = []

    def add_alert_rule(self, rule: Dict[str, Any]):
        """Add an alert rule"""
        required_fields = ['name', 'condition', 'level', 'message']
        if not all(field in rule for field in required_fields):
            raise ValueError(f"Alert rule must contain: {required_fields}")

        self.alert_rules.append(rule)
        logger.debug(f"Added alert rule: {rule['name']}")

    def add_notification_handler(self, handler: Callable[[Alert], None]):
        """Add a notification handler function"""
        self.notification_handlers.append(handler)

    async def create_alert(self, level: AlertLevel, message: str,
                          component: str, metadata: Optional[Dict[str, Any]] = None) -> Alert:
        """Create a new alert"""
        alert_id = f"{component}_{int(time.time())}"

        alert = Alert(
            id=alert_id,
            level=level,
            message=message,
            component=component,
            timestamp=datetime.now(),
            metadata=metadata
        )

        self.active_alerts[alert_id] = alert

        # Store in database
        try:
            with sqlite3.connect(self.metrics_collector.db_path) as conn:
                conn.execute("""
                    INSERT INTO alerts (id, level, message, component, timestamp, metadata)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    alert.id,
                    alert.level.value,
                    alert.message,
                    alert.component,
                    alert.timestamp.isoformat(),
                    json.dumps(alert.metadata) if alert.metadata else None
                ))
                conn.commit()

        except Exception as e:
            logger.error(f"Failed to store alert: {e}")

        # Send notifications
        for handler in self.notification_handlers:
            try:
                await handler(alert) if asyncio.iscoroutinefunction(handler) else handler(alert)
            except Exception as e:
                logger.error(f"Notification handler failed: {e}")

        logger.warning(f"Alert created: [{alert.level.value}] {alert.message}")
        return alert

    async def acknowledge_alert(self, alert_id: str, user: str = "system") -> bool:
        """Acknowledge an alert"""
        if alert_id in self.active_alerts:
            self.active_alerts[alert_id].acknowledged = True

            try:
                with sqlite3.connect(self.metrics_collector.db_path) as conn:
                    conn.execute(
                        "UPDATE alerts SET acknowledged = TRUE WHERE id = ?",
                        (alert_id,)
                    )
                    conn.commit()

                logger.info(f"Alert {alert_id} acknowledged by {user}")
                return True

            except Exception as e:
                logger.error(f"Failed to acknowledge alert: {e}")

        return False

    async def resolve_alert(self, alert_id: str, user: str = "system") -> bool:
        """Resolve an alert"""
        if alert_id in self.active_alerts:
            self.active_alerts[alert_id].resolved = True

            try:
                with sqlite3.connect(self.metrics_collector.db_path) as conn:
                    conn.execute(
                        "UPDATE alerts SET resolved = TRUE WHERE id = ?",
                        (alert_id,)
                    )
                    conn.commit()

                logger.info(f"Alert {alert_id} resolved by {user}")
                del self.active_alerts[alert_id]
                return True

            except Exception as e:
                logger.error(f"Failed to resolve alert: {e}")

        return False

    async def check_alert_rules(self):
        """Check all alert rules and trigger alerts if conditions are met"""
        for rule in self.alert_rules:
            try:
                await self._evaluate_alert_rule(rule)
            except Exception as e:
                logger.error(f"Failed to evaluate alert rule {rule.get('name', 'unknown')}: {e}")

    async def _evaluate_alert_rule(self, rule: Dict[str, Any]):
        """Evaluate a single alert rule"""
        # This is a simplified implementation
        # In a real system, you'd want a more sophisticated rule engine

        condition = rule['condition']

        # Example: Check if metric threshold is exceeded
        if condition['type'] == 'threshold':
            metric_name = condition['metric']
            threshold = condition['threshold']
            operator = condition.get('operator', '>')

            # Get recent metric value
            metrics = await self.metrics_collector.get_metrics(
                name=metric_name,
                start_time=datetime.now() - timedelta(minutes=5),
                limit=1
            )

            if metrics:
                current_value = metrics[0]['value']

                triggered = False
                if operator == '>' and current_value > threshold:
                    triggered = True
                elif operator == '<' and current_value < threshold:
                    triggered = True
                elif operator == '==' and current_value == threshold:
                    triggered = True

                if triggered:
                    # Check if alert already active to avoid spam
                    existing_alert = any(
                        alert.component == rule['component'] and not alert.resolved
                        for alert in self.active_alerts.values()
                    )

                    if not existing_alert:
                        await self.create_alert(
                            level=AlertLevel(rule['level']),
                            message=rule['message'].format(
                                metric=metric_name,
                                value=current_value,
                                threshold=threshold
                            ),
                            component=rule['component'],
                            metadata={
                                'rule_name': rule['name'],
                                'metric_value': current_value,
                                'threshold': threshold
                            }
                        )


class SystemMonitor:
    """Comprehensive system monitoring"""

    def __init__(self, metrics_collector: MetricsCollector):
        self.metrics_collector = metrics_collector
        self.monitoring_active = False

    async def start_monitoring(self, interval: int = 60):
        """Start continuous system monitoring"""
        self.monitoring_active = True
        logger.info("System monitoring started")

        while self.monitoring_active:
            try:
                await self.collect_system_metrics()
                await asyncio.sleep(interval)
            except Exception as e:
                logger.error(f"System monitoring error: {e}")
                await asyncio.sleep(interval)

    def stop_monitoring(self):
        """Stop system monitoring"""
        self.monitoring_active = False
        logger.info("System monitoring stopped")

    async def collect_system_metrics(self):
        """Collect comprehensive system metrics"""
        try:
            # CPU metrics
            cpu_percent = psutil.cpu_percent(interval=1)
            cpu_count = psutil.cpu_count()
            load_avg = psutil.getloadavg()

            self.metrics_collector.set_gauge("system.cpu.percent", cpu_percent)
            self.metrics_collector.set_gauge("system.cpu.count", cpu_count)
            self.metrics_collector.set_gauge("system.load.1min", load_avg[0])
            self.metrics_collector.set_gauge("system.load.5min", load_avg[1])
            self.metrics_collector.set_gauge("system.load.15min", load_avg[2])

            # Memory metrics
            memory = psutil.virtual_memory()
            self.metrics_collector.set_gauge("system.memory.total", memory.total)
            self.metrics_collector.set_gauge("system.memory.available", memory.available)
            self.metrics_collector.set_gauge("system.memory.percent", memory.percent)
            self.metrics_collector.set_gauge("system.memory.used", memory.used)

            # Disk metrics
            disk = psutil.disk_usage('/')
            self.metrics_collector.set_gauge("system.disk.total", disk.total)
            self.metrics_collector.set_gauge("system.disk.used", disk.used)
            self.metrics_collector.set_gauge("system.disk.free", disk.free)
            self.metrics_collector.set_gauge("system.disk.percent", disk.percent)

            # Process metrics
            process = psutil.Process()
            process_memory = process.memory_info()

            self.metrics_collector.set_gauge("process.memory.rss", process_memory.rss)
            self.metrics_collector.set_gauge("process.memory.vms", process_memory.vms)
            self.metrics_collector.set_gauge("process.cpu.percent", process.cpu_percent())
            self.metrics_collector.set_gauge("process.threads", process.num_threads())

            # Network metrics (if available)
            try:
                network = psutil.net_io_counters()
                self.metrics_collector.set_gauge("network.bytes.sent", network.bytes_sent)
                self.metrics_collector.set_gauge("network.bytes.recv", network.bytes_recv)
                self.metrics_collector.set_gauge("network.packets.sent", network.packets_sent)
                self.metrics_collector.set_gauge("network.packets.recv", network.packets_recv)
            except AttributeError:
                # Network metrics not available on this system
                pass

        except Exception as e:
            logger.error(f"Failed to collect system metrics: {e}")


# Default notification handlers
async def log_notification_handler(alert: Alert):
    """Log-based notification handler"""
    level_map = {
        AlertLevel.INFO: logger.info,
        AlertLevel.WARNING: logger.warning,
        AlertLevel.ERROR: logger.error,
        AlertLevel.CRITICAL: logger.critical
    }

    log_func = level_map.get(alert.level, logger.info)
    log_func(f"ALERT [{alert.component}]: {alert.message}")


def setup_default_alert_rules(alert_manager: AlertManager):
    """Setup common alert rules"""

    # High CPU usage
    alert_manager.add_alert_rule({
        'name': 'high_cpu_usage',
        'condition': {
            'type': 'threshold',
            'metric': 'system.cpu.percent',
            'operator': '>',
            'threshold': 80
        },
        'level': 'warning',
        'message': 'High CPU usage detected: {value}% (threshold: {threshold}%)',
        'component': 'system'
    })

    # High memory usage
    alert_manager.add_alert_rule({
        'name': 'high_memory_usage',
        'condition': {
            'type': 'threshold',
            'metric': 'system.memory.percent',
            'operator': '>',
            'threshold': 85
        },
        'level': 'warning',
        'message': 'High memory usage detected: {value}% (threshold: {threshold}%)',
        'component': 'system'
    })

    # High disk usage
    alert_manager.add_alert_rule({
        'name': 'high_disk_usage',
        'condition': {
            'type': 'threshold',
            'metric': 'system.disk.percent',
            'operator': '>',
            'threshold': 90
        },
        'level': 'error',
        'message': 'High disk usage detected: {value}% (threshold: {threshold}%)',
        'component': 'system'
    })


# Example usage and testing
async def main():
    """Example usage of monitoring system"""

    # Initialize components
    metrics_collector = MetricsCollector()
    alert_manager = AlertManager(metrics_collector)
    system_monitor = SystemMonitor(metrics_collector)

    # Setup default alert rules and handlers
    setup_default_alert_rules(alert_manager)
    alert_manager.add_notification_handler(log_notification_handler)

    # Record some example metrics
    metrics_collector.increment_counter("app.requests", 1, {"endpoint": "/api/status"})
    metrics_collector.set_gauge("app.connections", 42)

    # Use timer context
    with metrics_collector.timer_context("database.query", {"table": "articles"}):
        await asyncio.sleep(0.1)  # Simulate database query

    # Flush metrics
    await metrics_collector.flush_metrics()

    # Start system monitoring
    monitor_task = asyncio.create_task(system_monitor.start_monitoring(interval=10))

    # Check alerts periodically
    async def alert_checker():
        while True:
            await alert_manager.check_alert_rules()
            await asyncio.sleep(30)

    alert_task = asyncio.create_task(alert_checker())

    # Run for a short time for demonstration
    await asyncio.sleep(60)

    # Cleanup
    system_monitor.stop_monitoring()
    alert_task.cancel()
    monitor_task.cancel()

    # Get metrics summary
    summary = await metrics_collector.get_metric_summary("system.cpu.percent")
    print(f"CPU usage summary: {summary}")


if __name__ == "__main__":
    asyncio.run(main())