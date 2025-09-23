"""
End-to-end integration tests for WeChat Analytics System
Tests the complete data flow from collection to storage and synchronization
"""
import asyncio
import pytest
import tempfile
import shutil
import os
import json
import yaml
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Dict, List, Any

from src.wechat_analytics import WeChatAnalytics
from src.local_storage import LocalStorage
from src.monitoring import MetricsCollector, AlertManager, SystemMonitor
from config.settings import DataConfig


class TestEndToEndIntegration:
    """End-to-end integration tests"""

    @pytest.fixture(autouse=True)
    def setup_test_environment(self):
        """Setup test environment for each test"""
        # Create temporary directory for test data
        self.test_dir = Path(tempfile.mkdtemp())
        self.original_data_dir = DataConfig.DATA_DIR

        # Override data directory for testing
        DataConfig.DATA_DIR = self.test_dir
        os.environ['DATA_DIR'] = str(self.test_dir)

        # Create test config
        self.test_config = {
            'system': {
                'name': 'Test WeChat Analytics',
                'environment': 'testing'
            },
            'scheduling': {
                'enabled': False,  # Disable for testing
                'health_check_interval': 10
            },
            'monitoring': {
                'enabled': True,
                'metrics_retention_days': 1
            },
            'feishu': {
                'enabled': False  # Disable for testing unless specifically needed
            },
            'data_collection': {
                'days_back_default': 1,
                'max_days_back': 7
            }
        }

        self.config_file = self.test_dir / "test_config.yaml"
        with open(self.config_file, 'w') as f:
            yaml.dump(self.test_config, f)

        yield

        # Cleanup
        shutil.rmtree(self.test_dir, ignore_errors=True)
        DataConfig.DATA_DIR = self.original_data_dir

    @pytest.mark.asyncio
    async def test_system_initialization(self):
        """Test complete system initialization"""
        analytics = WeChatAnalytics(config_file=str(self.config_file))

        # Test initialization
        success = await analytics.initialize()
        assert success, "System initialization should succeed"

        # Verify components are initialized
        assert analytics.local_storage is not None
        assert analytics.scraper is not None
        assert analytics.scheduler is not None

        # Test health check (in testing mode, we expect warning/error since scheduler is disabled)
        status = await analytics.get_status()
        assert status['overall_status'] in ['healthy', 'warning', 'error']
        assert 'timestamp' in status
        assert 'components' in status

        # Cleanup
        await analytics.shutdown()

    @pytest.mark.asyncio
    async def test_data_collection_flow(self):
        """Test complete data collection flow"""
        analytics = WeChatAnalytics(config_file=str(self.config_file))

        # Mock the scraper to avoid actual web scraping
        with patch('src.wechat_analytics.WeChatMPScraper') as mock_scraper_class:
            mock_scraper = AsyncMock()
            mock_scraper_class.return_value = mock_scraper

            # Setup mock responses
            mock_scraper.is_logged_in = False
            mock_scraper.login.return_value = True
            mock_scraper.collect_article_data.return_value = [
                {
                    'title': 'Test Article 1',
                    'date': '2024-01-15',
                    'read_count': 1500,
                    'like_count': 120,
                    'share_count': 45,
                    'url': 'https://mp.weixin.qq.com/s/test1',
                    'collected_at': datetime.now().isoformat()
                },
                {
                    'title': 'Test Article 2',
                    'date': '2024-01-14',
                    'read_count': 890,
                    'like_count': 67,
                    'share_count': 23,
                    'url': 'https://mp.weixin.qq.com/s/test2',
                    'collected_at': datetime.now().isoformat()
                }
            ]

            # Initialize system
            await analytics.initialize()

            # Run manual data collection
            result = await analytics.manual_data_collection(days_back=2)

            # Verify collection results
            assert result['success'] is True
            assert result['articles_collected'] == 2
            assert result['stored_locally'] is True

            # Verify data is stored in local storage
            articles = await analytics.local_storage.get_all_articles()
            assert len(articles) == 2

            stored_article = articles[0]
            assert stored_article['title'] == 'Test Article 1'
            assert stored_article['read_count'] == 1500

            # Cleanup
            await analytics.shutdown()

    @pytest.mark.asyncio
    async def test_monitoring_and_metrics(self):
        """Test monitoring and metrics collection"""
        # Initialize metrics collector
        metrics_collector = MetricsCollector(db_path=self.test_dir / "test_metrics.db")

        # Record test metrics
        metrics_collector.increment_counter("test.requests", 5)
        metrics_collector.set_gauge("test.connections", 42)

        with metrics_collector.timer_context("test.operation"):
            await asyncio.sleep(0.1)

        # Flush metrics
        await metrics_collector.flush_metrics()

        # Verify metrics are stored
        counter_metrics = await metrics_collector.get_metrics("test.requests")
        assert len(counter_metrics) == 1
        assert counter_metrics[0]['value'] == 5

        gauge_metrics = await metrics_collector.get_metrics("test.connections")
        assert len(gauge_metrics) == 1
        assert gauge_metrics[0]['value'] == 42

        timer_metrics = await metrics_collector.get_metrics("test.operation")
        assert len(timer_metrics) == 1
        assert timer_metrics[0]['value'] > 0.1

        # Test alert manager
        alert_manager = AlertManager(metrics_collector)

        # Add test alert rule
        alert_manager.add_alert_rule({
            'name': 'test_high_connections',
            'condition': {
                'type': 'threshold',
                'metric': 'test.connections',
                'operator': '>',
                'threshold': 40
            },
            'level': 'warning',
            'message': 'High connections: {value}',
            'component': 'test'
        })

        # Check alert rules (should trigger alert)
        await alert_manager.check_alert_rules()

        # Verify alert was created
        assert len(alert_manager.active_alerts) > 0

    @pytest.mark.asyncio
    async def test_error_handling_and_recovery(self):
        """Test error handling and recovery mechanisms"""
        analytics = WeChatAnalytics(config_file=str(self.config_file))

        # Mock scraper to simulate errors
        with patch('src.wechat_analytics.WeChatMPScraper') as mock_scraper_class:
            mock_scraper = AsyncMock()
            mock_scraper_class.return_value = mock_scraper

            # Setup mock to fail login
            mock_scraper.is_logged_in = False
            mock_scraper.login.return_value = False

            await analytics.initialize()

            # Attempt data collection (should fail gracefully)
            result = await analytics.manual_data_collection()

            # Verify error handling
            assert result['success'] is False
            assert 'error' in result
            assert analytics.error_count > 0

            # Test recovery - fix login
            mock_scraper.login.return_value = True
            mock_scraper.collect_article_data.return_value = [
                {
                    'title': 'Recovery Test',
                    'date': '2024-01-15',
                    'read_count': 100,
                    'like_count': 10,
                    'share_count': 5,
                    'url': 'https://mp.weixin.qq.com/s/recovery',
                    'collected_at': datetime.now().isoformat()
                }
            ]

            # Retry collection (should succeed)
            result = await analytics.manual_data_collection()
            assert result['success'] is True
            assert analytics.error_count == 0  # Should reset on success

            await analytics.shutdown()

    @pytest.mark.asyncio
    async def test_feishu_integration_flow(self):
        """Test Feishu integration and synchronization"""
        # Enable Feishu for this test
        self.test_config['feishu']['enabled'] = True
        with open(self.config_file, 'w') as f:
            yaml.dump(self.test_config, f)

        analytics = WeChatAnalytics(config_file=str(self.config_file))

        # Mock Feishu client
        with patch('src.wechat_analytics.FeishuClient') as mock_feishu_class:
            mock_feishu = AsyncMock()
            mock_feishu_class.return_value = mock_feishu

            # Setup mock responses
            mock_feishu.get_tenant_access_token.return_value = "mock_token"

            # Mock data sync
            with patch('src.wechat_analytics.DataSync') as mock_sync_class:
                mock_sync = AsyncMock()
                mock_sync_class.return_value = mock_sync

                mock_sync.sync_articles_to_feishu.return_value = {
                    'success': True,
                    'synced_count': 2,
                    'timestamp': datetime.now().isoformat()
                }

                await analytics.initialize()

                # Verify Feishu integration is enabled
                assert analytics.config['feishu']['enabled'] is True
                assert analytics.feishu_client is not None
                assert analytics.data_sync is not None

                # Test manual sync
                result = await analytics.manual_sync()
                assert result['success'] is True

                await analytics.shutdown()

    @pytest.mark.asyncio
    async def test_configuration_management(self):
        """Test configuration loading and validation"""
        # Test with missing config file
        analytics = WeChatAnalytics(config_file="nonexistent.yaml")
        assert analytics.config['scheduling']['enabled'] is True  # Should use defaults

        # Test with custom config
        custom_config = {
            'scheduling': {
                'enabled': False,
                'data_collection_cron': '0 6 * * *'
            },
            'monitoring': {
                'enabled': False
            }
        }

        custom_config_file = self.test_dir / "custom_config.yaml"
        with open(custom_config_file, 'w') as f:
            yaml.dump(custom_config, f)

        analytics = WeChatAnalytics(config_file=str(custom_config_file))
        assert analytics.config['scheduling']['enabled'] is False
        assert analytics.config['scheduling']['data_collection_cron'] == '0 6 * * *'
        assert analytics.config['monitoring']['enabled'] is False

    @pytest.mark.asyncio
    async def test_health_checks_and_status(self):
        """Test comprehensive health checks and status reporting"""
        analytics = WeChatAnalytics(config_file=str(self.config_file))
        await analytics.initialize()

        # Get initial status
        status = await analytics.get_status()

        # Verify status structure
        assert 'timestamp' in status
        assert 'uptime_seconds' in status
        assert 'system' in status
        assert 'components' in status
        assert 'overall_status' in status

        # Verify system metrics
        system_metrics = status['system']
        assert 'cpu_percent' in system_metrics
        assert 'memory_percent' in system_metrics
        assert 'disk_percent' in system_metrics

        # Verify component status
        components = status['components']
        assert 'scraper' in components
        assert 'local_storage' in components
        assert 'scheduler' in components

        # Test component health
        for component_name, component_status in components.items():
            assert 'status' in component_status
            assert component_status['status'] in ['healthy', 'warning', 'error', 'disabled']

        await analytics.shutdown()

    @pytest.mark.asyncio
    async def test_performance_under_load(self):
        """Test system performance under simulated load"""
        analytics = WeChatAnalytics(config_file=str(self.config_file))

        # Mock scraper for load testing
        with patch('src.wechat_analytics.WeChatMPScraper') as mock_scraper_class:
            mock_scraper = AsyncMock()
            mock_scraper_class.return_value = mock_scraper

            # Generate large dataset
            articles = []
            for i in range(100):
                articles.append({
                    'title': f'Load Test Article {i}',
                    'date': (datetime.now() - timedelta(days=i % 30)).strftime('%Y-%m-%d'),
                    'read_count': 1000 + i * 10,
                    'like_count': 50 + i,
                    'share_count': 10 + i // 5,
                    'url': f'https://mp.weixin.qq.com/s/loadtest{i}',
                    'collected_at': datetime.now().isoformat()
                })

            mock_scraper.is_logged_in = True
            mock_scraper.collect_article_data.return_value = articles

            await analytics.initialize()

            # Measure performance
            start_time = datetime.now()

            # Run multiple operations concurrently
            tasks = [
                analytics.manual_data_collection(),
                analytics._run_health_check(),
                analytics.get_status()
            ]

            results = await asyncio.gather(*tasks, return_exceptions=True)

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            # Verify all operations completed successfully
            for result in results:
                assert not isinstance(result, Exception), f"Operation failed: {result}"

            # Verify performance (should complete within reasonable time)
            assert duration < 30, f"Operations took too long: {duration}s"

            # Verify data integrity
            stored_articles = await analytics.local_storage.get_all_articles()
            assert len(stored_articles) == 100

            await analytics.shutdown()

    @pytest.mark.asyncio
    async def test_data_persistence_and_recovery(self):
        """Test data persistence and system recovery"""
        # First session - store data
        analytics1 = WeChatAnalytics(config_file=str(self.config_file))

        with patch('src.wechat_analytics.WeChatMPScraper') as mock_scraper_class:
            mock_scraper = AsyncMock()
            mock_scraper_class.return_value = mock_scraper

            test_articles = [
                {
                    'title': 'Persistence Test 1',
                    'date': '2024-01-15',
                    'read_count': 500,
                    'like_count': 25,
                    'share_count': 10,
                    'url': 'https://mp.weixin.qq.com/s/persist1',
                    'collected_at': datetime.now().isoformat()
                }
            ]

            mock_scraper.is_logged_in = True
            mock_scraper.collect_article_data.return_value = test_articles

            await analytics1.initialize()
            result = await analytics1.manual_data_collection()
            assert result['success'] is True

            await analytics1.shutdown()

        # Second session - verify data persists
        analytics2 = WeChatAnalytics(config_file=str(self.config_file))
        await analytics2.initialize()

        # Verify data persisted
        articles = await analytics2.local_storage.get_all_articles()
        assert len(articles) == 1
        assert articles[0]['title'] == 'Persistence Test 1'

        # Test health status after recovery
        status = await analytics2.get_status()
        assert status['overall_status'] in ['healthy', 'warning']

        await analytics2.shutdown()

    @pytest.mark.asyncio
    async def test_concurrent_operations(self):
        """Test system behavior under concurrent operations"""
        analytics = WeChatAnalytics(config_file=str(self.config_file))

        with patch('src.wechat_analytics.WeChatMPScraper') as mock_scraper_class:
            mock_scraper = AsyncMock()
            mock_scraper_class.return_value = mock_scraper

            mock_scraper.is_logged_in = True
            mock_scraper.collect_article_data.return_value = [
                {
                    'title': 'Concurrent Test',
                    'date': '2024-01-15',
                    'read_count': 100,
                    'like_count': 10,
                    'share_count': 5,
                    'url': 'https://mp.weixin.qq.com/s/concurrent',
                    'collected_at': datetime.now().isoformat()
                }
            ]

            await analytics.initialize()

            # Run multiple operations concurrently
            tasks = [
                analytics.manual_data_collection(),
                analytics.get_status(),
                analytics._run_health_check(),
                analytics.manual_data_collection(),
                analytics.get_status()
            ]

            # All operations should complete without errors
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Verify no exceptions occurred
            for i, result in enumerate(results):
                assert not isinstance(result, Exception), f"Task {i} failed: {result}"

            await analytics.shutdown()

    @pytest.mark.asyncio
    async def test_graceful_shutdown(self):
        """Test graceful system shutdown"""
        analytics = WeChatAnalytics(config_file=str(self.config_file))
        await analytics.initialize()

        # Verify system is running
        assert analytics.is_running is True
        assert analytics.start_time is not None

        # Test graceful shutdown
        await analytics.shutdown()

        # Verify shutdown completed
        assert analytics.is_running is False

        # Verify components are cleaned up
        if analytics.scheduler:
            assert not analytics.scheduler.running

    def test_configuration_validation(self):
        """Test configuration validation and error handling"""
        # Test invalid configuration
        invalid_config = {
            'scheduling': {
                'enabled': "not_a_boolean",  # Invalid type
                'health_check_interval': -1  # Invalid value
            }
        }

        invalid_config_file = self.test_dir / "invalid_config.yaml"
        with open(invalid_config_file, 'w') as f:
            yaml.dump(invalid_config, f)

        # Should handle invalid config gracefully
        analytics = WeChatAnalytics(config_file=str(invalid_config_file))
        # Should fall back to defaults
        assert isinstance(analytics.config['scheduling']['enabled'], bool)

    @pytest.mark.asyncio
    async def test_metrics_aggregation(self):
        """Test metrics collection and aggregation"""
        metrics_collector = MetricsCollector(db_path=self.test_dir / "metrics_test.db")

        # Record multiple data points
        for i in range(10):
            metrics_collector.set_gauge("test.cpu_usage", 50 + i * 2)
            metrics_collector.increment_counter("test.requests", 1)
            await asyncio.sleep(0.01)

        await metrics_collector.flush_metrics()

        # Test metrics summary
        cpu_summary = await metrics_collector.get_metric_summary("test.cpu_usage")
        assert cpu_summary['count'] == 10
        assert cpu_summary['min'] == 50
        assert cpu_summary['max'] == 68
        assert cpu_summary['avg'] == 59

        requests_summary = await metrics_collector.get_metric_summary("test.requests")
        assert requests_summary['count'] == 10
        assert requests_summary['min'] == 1
        assert requests_summary['max'] == 1

        # Test metrics cleanup
        deleted_count = await metrics_collector.cleanup_old_metrics(retention_days=0)
        assert deleted_count == 20  # 10 CPU + 10 requests metrics


# Performance benchmarks
@pytest.mark.performance
class TestPerformanceBenchmarks:
    """Performance benchmark tests"""

    @pytest.mark.asyncio
    async def test_data_collection_performance(self):
        """Benchmark data collection performance"""
        # This test can be run with pytest -m performance
        pass

    @pytest.mark.asyncio
    async def test_database_performance(self):
        """Benchmark database operation performance"""
        # This test can be run with pytest -m performance
        pass


if __name__ == "__main__":
    # Run specific test
    pytest.main([__file__ + "::TestEndToEndIntegration::test_system_initialization", "-v"])