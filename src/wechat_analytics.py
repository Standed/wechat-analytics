"""
WeChatAnalytics - Main orchestrator class for WeChat Official Account analytics system
Integrates all components for automated data collection, processing, and synchronization
"""
import asyncio
import signal
import sys
import time
import traceback
from typing import Dict, List, Optional, Any, Callable
from datetime import datetime, timedelta
from pathlib import Path
import yaml
import psutil
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from loguru import logger

from src.wechat_mp_scraper import WeChatMPScraper
from src.feishu_client import FeishuClient
from src.data_sync import DataSync
from src.local_storage import LocalStorage
from src.data_extractor import DataExtractor
from config.settings import FeishuConfig, DataConfig, LoggingConfig


class WeChatAnalytics:
    """
    Main orchestrator for WeChat Official Account analytics system

    Features:
    - Automated data collection scheduling
    - Integrated error handling and recovery
    - Health monitoring and status reporting
    - Multi-component coordination
    - Production-ready deployment support
    """

    def __init__(self, config_file: Optional[str] = None):
        """Initialize the analytics system"""
        self.config_file = config_file
        self.config: Dict[str, Any] = {}
        self.is_running = False
        self.start_time: Optional[datetime] = None

        # Component instances
        self.scheduler: Optional[AsyncIOScheduler] = None
        self.scraper: Optional[WeChatMPScraper] = None
        self.feishu_client: Optional[FeishuClient] = None
        self.data_sync: Optional[DataSync] = None
        self.local_storage: Optional[LocalStorage] = None

        # System monitoring
        self.health_status: Dict[str, Any] = {}
        self.last_successful_run: Optional[datetime] = None
        self.error_count = 0
        self.max_errors = 5

        # Graceful shutdown handling
        self._shutdown_event = asyncio.Event()
        self._setup_signal_handlers()

        # Load configuration
        self._load_config()
        self._setup_logging()

    def _load_config(self):
        """Load configuration from YAML file or use defaults"""
        if self.config_file and Path(self.config_file).exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    self.config = yaml.safe_load(f) or {}
                logger.info(f"Loaded configuration from {self.config_file}")
            except Exception as e:
                logger.warning(f"Failed to load config file {self.config_file}: {e}")
                self.config = {}

        # Set default configuration
        self.config.setdefault('scheduling', {
            'enabled': True,
            'data_collection_cron': '0 9 * * *',  # Daily at 9 AM
            'health_check_interval': 300,  # 5 minutes
            'sync_interval': 3600,  # 1 hour
            'max_retries': 3,
            'retry_delay': 30
        })

        self.config.setdefault('monitoring', {
            'enabled': True,
            'metrics_retention_days': 30,
            'alert_on_failure': True,
            'health_check_timeout': 60
        })

        self.config.setdefault('feishu', {
            'enabled': FeishuConfig.APP_ID and FeishuConfig.APP_SECRET,
            'auto_sync': FeishuConfig.AUTO_SYNC,
            'sync_batch_size': FeishuConfig.SYNC_BATCH_SIZE
        })

    def _setup_logging(self):
        """Configure enhanced logging for production"""
        # Remove default logger
        logger.remove()

        # Console logging
        logger.add(
            sys.stdout,
            format=LoggingConfig.LOG_FORMAT,
            level=LoggingConfig.LOG_LEVEL,
            colorize=True
        )

        # File logging with rotation
        logger.add(
            LoggingConfig.LOG_FILE,
            format=LoggingConfig.LOG_FORMAT,
            level=LoggingConfig.LOG_LEVEL,
            rotation="1 day",
            retention="30 days",
            compression="zip"
        )

        # Error file logging
        error_log_file = LoggingConfig.LOGS_DIR / "error.log"
        logger.add(
            error_log_file,
            format=LoggingConfig.LOG_FORMAT,
            level="ERROR",
            rotation="1 week",
            retention="60 days",
            compression="zip"
        )

    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown"""
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, initiating graceful shutdown...")
            asyncio.create_task(self.shutdown())

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

    async def initialize(self) -> bool:
        """Initialize all system components"""
        try:
            logger.info("Initializing WeChat Analytics system...")

            # Initialize local storage
            self.local_storage = LocalStorage()

            # Initialize scraper
            self.scraper = WeChatMPScraper()
            await self.scraper.setup()

            # Initialize Feishu client if enabled
            if self.config['feishu']['enabled']:
                self.feishu_client = FeishuClient(
                    app_id=FeishuConfig.APP_ID,
                    app_secret=FeishuConfig.APP_SECRET
                )

                # Test Feishu connection
                if self.feishu_client.authenticate():
                    logger.info("Feishu integration initialized successfully")
                else:
                    logger.warning("Feishu integration failed, continuing without sync")
                    self.config['feishu']['enabled'] = False

            # Initialize data sync if Feishu is available
            if self.config['feishu']['enabled']:
                self.data_sync = DataSync(
                    feishu_client=self.feishu_client,
                    local_storage=self.local_storage
                )

            # Initialize scheduler
            self.scheduler = AsyncIOScheduler()
            self._setup_scheduled_tasks()

            logger.info("System initialization completed successfully")
            return True

        except Exception as e:
            logger.error(f"System initialization failed: {e}")
            logger.error(traceback.format_exc())
            return False

    def _setup_scheduled_tasks(self):
        """Setup all scheduled tasks"""
        if not self.config['scheduling']['enabled']:
            logger.info("Scheduling disabled, skipping task setup")
            return

        # Data collection task
        self.scheduler.add_job(
            self._run_data_collection,
            CronTrigger.from_crontab(self.config['scheduling']['data_collection_cron']),
            id='data_collection',
            name='Daily Data Collection',
            max_instances=1,
            replace_existing=True
        )

        # Health check task
        self.scheduler.add_job(
            self._run_health_check,
            IntervalTrigger(seconds=self.config['scheduling']['health_check_interval']),
            id='health_check',
            name='System Health Check',
            max_instances=1,
            replace_existing=True
        )

        # Data sync task (if Feishu enabled)
        if self.config['feishu']['enabled'] and self.config['feishu']['auto_sync']:
            self.scheduler.add_job(
                self._run_data_sync,
                IntervalTrigger(seconds=self.config['scheduling']['sync_interval']),
                id='data_sync',
                name='Feishu Data Synchronization',
                max_instances=1,
                replace_existing=True
            )

        logger.info("Scheduled tasks configured successfully")

    async def start(self) -> None:
        """Start the analytics system"""
        try:
            if not await self.initialize():
                raise RuntimeError("System initialization failed")

            self.is_running = True
            self.start_time = datetime.now()

            # Start scheduler
            if self.scheduler:
                self.scheduler.start()
                logger.info("Task scheduler started")

            logger.info("WeChat Analytics system started successfully")

            # Run initial health check
            await self._run_health_check()

            # Wait for shutdown signal
            await self._shutdown_event.wait()

        except Exception as e:
            logger.error(f"Failed to start system: {e}")
            logger.error(traceback.format_exc())
            raise

    async def shutdown(self) -> None:
        """Gracefully shutdown the system"""
        logger.info("Shutting down WeChat Analytics system...")

        self.is_running = False

        # Stop scheduler
        if self.scheduler and self.scheduler.running:
            self.scheduler.shutdown(wait=True)
            logger.info("Task scheduler stopped")

        # Cleanup components
        if self.scraper:
            await self.scraper.cleanup()

        # LocalStorage uses SQLite connections that auto-close, no explicit close needed
        # if self.local_storage:
        #     await self.local_storage.close()

        logger.info("System shutdown completed")
        self._shutdown_event.set()

    async def _run_data_collection(self) -> bool:
        """Execute data collection task"""
        task_start = datetime.now()
        logger.info("Starting scheduled data collection...")

        try:
            if not self.scraper:
                raise RuntimeError("Scraper not initialized")

            # Check if already logged in or need to login
            if not self.scraper.is_logged_in:
                logger.info("Attempting to login to WeChat MP...")
                login_success = await self.scraper.login(timeout=300)
                if not login_success:
                    raise RuntimeError("Failed to login to WeChat MP")

            # Collect article data
            articles = await self.scraper.collect_article_data(
                days_back=1,  # Collect yesterday's data
                include_analytics=True
            )

            if articles:
                logger.info(f"Collected data for {len(articles)} articles")

                # Store data locally
                if self.local_storage:
                    await self.local_storage.store_articles(articles)
                    logger.info("Data stored to local database")

                # Trigger sync if enabled
                if self.config['feishu']['enabled'] and self.data_sync:
                    await self._run_data_sync()

                self.last_successful_run = datetime.now()
                self.error_count = 0  # Reset error count on success

                duration = (datetime.now() - task_start).total_seconds()
                logger.info(f"Data collection completed successfully in {duration:.2f}s")
                return True
            else:
                logger.warning("No articles collected")
                return False

        except Exception as e:
            self.error_count += 1
            logger.error(f"Data collection failed (error #{self.error_count}): {e}")
            logger.error(traceback.format_exc())

            # Check if we've exceeded max errors
            if self.error_count >= self.max_errors:
                logger.critical(f"Max error count ({self.max_errors}) reached, system may need attention")

            return False

    async def _run_data_sync(self) -> bool:
        """Execute data synchronization task"""
        if not self.config['feishu']['enabled'] or not self.data_sync:
            return True

        logger.info("Starting data synchronization...")

        try:
            # Get unsync'd articles from local storage
            if not self.local_storage:
                raise RuntimeError("Local storage not initialized")

            unsynced_articles = await self.local_storage.get_unsynced_articles(
                limit=self.config['feishu']['sync_batch_size']
            )

            if unsynced_articles:
                sync_result = await self.data_sync.sync_articles_to_feishu(
                    unsynced_articles,
                    conflict_strategy="newest_wins"
                )

                if sync_result.get('success', False):
                    synced_count = sync_result.get('synced_count', 0)
                    logger.info(f"Successfully synced {synced_count} articles to Feishu")
                    return True
                else:
                    logger.error(f"Data sync failed: {sync_result.get('error', 'Unknown error')}")
                    return False
            else:
                logger.debug("No unsynced articles found")
                return True

        except Exception as e:
            logger.error(f"Data synchronization failed: {e}")
            logger.error(traceback.format_exc())
            return False

    async def _run_health_check(self) -> Dict[str, Any]:
        """Execute system health check"""
        logger.debug("Running system health check...")

        health_status = {
            'timestamp': datetime.now().isoformat(),
            'uptime_seconds': 0,
            'system': {},
            'components': {},
            'overall_status': 'healthy'
        }

        try:
            # Calculate uptime
            if self.start_time:
                uptime = datetime.now() - self.start_time
                health_status['uptime_seconds'] = int(uptime.total_seconds())

            # System metrics
            process = psutil.Process()
            health_status['system'] = {
                'cpu_percent': psutil.cpu_percent(),
                'memory_percent': psutil.virtual_memory().percent,
                'disk_percent': psutil.disk_usage('/').percent,
                'process_memory_mb': process.memory_info().rss / 1024 / 1024,
                'process_cpu_percent': process.cpu_percent()
            }

            # Component health checks
            components = health_status['components']

            # Check scraper
            if self.scraper:
                components['scraper'] = {
                    'status': 'healthy' if self.scraper.is_logged_in else 'warning',
                    'last_login': self.scraper.login_timestamp.isoformat() if self.scraper.login_timestamp else None
                }
            else:
                components['scraper'] = {'status': 'error', 'message': 'Not initialized'}

            # Check local storage
            if self.local_storage:
                try:
                    article_count = await self.local_storage.get_article_count()
                    components['local_storage'] = {
                        'status': 'healthy',
                        'article_count': article_count
                    }
                except Exception as e:
                    components['local_storage'] = {'status': 'error', 'message': str(e)}
            else:
                components['local_storage'] = {'status': 'error', 'message': 'Not initialized'}

            # Check Feishu integration
            if self.config['feishu']['enabled'] and self.feishu_client:
                try:
                    token_valid = self.feishu_client.authenticate()
                    components['feishu'] = {
                        'status': 'healthy' if token_valid else 'error',
                        'enabled': True
                    }
                except Exception as e:
                    components['feishu'] = {'status': 'error', 'message': str(e)}
            else:
                components['feishu'] = {'status': 'disabled', 'enabled': False}

            # Check scheduler
            if self.scheduler:
                components['scheduler'] = {
                    'status': 'healthy' if self.scheduler.running else 'error',
                    'running_jobs': len(self.scheduler.get_jobs()),
                    'next_run': None
                }

                # Get next scheduled run
                jobs = self.scheduler.get_jobs()
                if jobs:
                    next_runs = [job.next_run_time for job in jobs if job.next_run_time]
                    if next_runs:
                        components['scheduler']['next_run'] = min(next_runs).isoformat()
            else:
                components['scheduler'] = {'status': 'error', 'message': 'Not initialized'}

            # Determine overall status
            error_components = [name for name, comp in components.items()
                             if comp.get('status') == 'error']
            warning_components = [name for name, comp in components.items()
                                if comp.get('status') == 'warning']

            if error_components:
                health_status['overall_status'] = 'error'
                health_status['issues'] = error_components
            elif warning_components:
                health_status['overall_status'] = 'warning'
                health_status['warnings'] = warning_components

            # Additional metrics
            health_status['metrics'] = {
                'last_successful_run': self.last_successful_run.isoformat() if self.last_successful_run else None,
                'error_count': self.error_count,
                'max_errors': self.max_errors
            }

            self.health_status = health_status

            if health_status['overall_status'] == 'error':
                logger.warning(f"Health check detected issues: {error_components}")
            else:
                logger.debug("Health check completed successfully")

        except Exception as e:
            logger.error(f"Health check failed: {e}")
            health_status['overall_status'] = 'error'
            health_status['error'] = str(e)

        return health_status

    async def get_status(self) -> Dict[str, Any]:
        """Get current system status"""
        if not self.health_status:
            await self._run_health_check()

        return self.health_status

    async def manual_data_collection(self, days_back: int = 1) -> Dict[str, Any]:
        """Manually trigger data collection"""
        logger.info(f"Manual data collection requested for {days_back} days")

        try:
            if not self.scraper:
                raise RuntimeError("Scraper not initialized")

            # Ensure logged in
            if not self.scraper.is_logged_in:
                login_success = await self.scraper.login(timeout=300)
                if not login_success:
                    raise RuntimeError("Failed to login to WeChat MP")

            # Collect data
            articles = await self.scraper.collect_article_data(
                days_back=days_back,
                include_analytics=True
            )

            result = {
                'success': True,
                'articles_collected': len(articles) if articles else 0,
                'timestamp': datetime.now().isoformat()
            }

            # Store locally
            if articles and self.local_storage:
                await self.local_storage.store_articles(articles)
                result['stored_locally'] = True

            # Sync to Feishu if enabled
            if articles and self.config['feishu']['enabled'] and self.data_sync:
                sync_result = await self.data_sync.sync_articles_to_feishu(articles)
                result['feishu_sync'] = sync_result

            logger.info(f"Manual data collection completed: {result}")
            return result

        except Exception as e:
            logger.error(f"Manual data collection failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }

    async def manual_sync(self, force: bool = False) -> Dict[str, Any]:
        """Manually trigger data synchronization"""
        if not self.config['feishu']['enabled']:
            return {'success': False, 'error': 'Feishu integration disabled'}

        logger.info("Manual data synchronization requested")

        try:
            if not self.data_sync or not self.local_storage:
                raise RuntimeError("Data sync components not initialized")

            # Get articles to sync
            if force:
                articles = await self.local_storage.get_all_articles()
            else:
                articles = await self.local_storage.get_unsynced_articles()

            if not articles:
                return {
                    'success': True,
                    'message': 'No articles to sync',
                    'timestamp': datetime.now().isoformat()
                }

            # Perform sync
            sync_result = await self.data_sync.sync_articles_to_feishu(
                articles,
                conflict_strategy="newest_wins"
            )

            logger.info(f"Manual sync completed: {sync_result}")
            return sync_result

        except Exception as e:
            logger.error(f"Manual sync failed: {e}")
            return {
                'success': False,
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }


# Main entry point
async def main():
    """Main entry point for the application"""
    import argparse

    parser = argparse.ArgumentParser(description='WeChat Official Account Analytics System')
    parser.add_argument('--config', '-c', help='Configuration file path')
    parser.add_argument('--manual-collection', '-m', type=int, metavar='DAYS',
                       help='Run manual data collection for specified days')
    parser.add_argument('--manual-sync', '-s', action='store_true',
                       help='Run manual data synchronization')
    parser.add_argument('--status', action='store_true',
                       help='Show system status and exit')
    parser.add_argument('--daemon', '-d', action='store_true',
                       help='Run as daemon (default mode)')

    args = parser.parse_args()

    # Create analytics instance
    analytics = WeChatAnalytics(config_file=args.config)

    try:
        if args.status:
            # Show status and exit
            if not await analytics.initialize():
                print("Failed to initialize system")
                return 1

            status = await analytics.get_status()
            print(yaml.dump(status, default_flow_style=False))
            return 0

        elif args.manual_collection:
            # Run manual collection and exit
            if not await analytics.initialize():
                print("Failed to initialize system")
                return 1

            result = await analytics.manual_data_collection(days_back=args.manual_collection)
            print(yaml.dump(result, default_flow_style=False))
            return 0 if result.get('success') else 1

        elif args.manual_sync:
            # Run manual sync and exit
            if not await analytics.initialize():
                print("Failed to initialize system")
                return 1

            result = await analytics.manual_sync()
            print(yaml.dump(result, default_flow_style=False))
            return 0 if result.get('success') else 1

        else:
            # Run as daemon (default)
            logger.info("Starting WeChat Analytics in daemon mode...")
            await analytics.start()
            return 0

    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        return 0
    except Exception as e:
        logger.error(f"Application error: {e}")
        logger.error(traceback.format_exc())
        return 1
    finally:
        await analytics.shutdown()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))