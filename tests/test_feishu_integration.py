"""
Comprehensive test suite for Feishu integration
Tests FeishuClient, DataSync, and end-to-end synchronization
"""
import pytest
import os
import json
import sqlite3
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
import responses

from src.feishu_client import FeishuClient
from src.data_sync import DataSync
from src.local_storage import LocalStorage
from src.utils import get_timestamp


class TestFeishuClient:
    """Test cases for FeishuClient"""

    @pytest.fixture
    def feishu_client(self):
        """Create a FeishuClient instance with test credentials"""
        with patch.dict(os.environ, {
            'FEISHU_APP_ID': 'test_app_id',
            'FEISHU_APP_SECRET': 'test_app_secret',
            'FEISHU_FOLDER_TOKEN': 'test_folder_token'
        }):
            return FeishuClient()

    @responses.activate
    def test_authenticate_success(self, feishu_client):
        """Test successful authentication"""
        # Mock authentication response
        responses.add(
            responses.POST,
            f"{FeishuClient.AUTH_URL}",
            json={
                "code": 0,
                "tenant_access_token": "test_token_123",
                "expire": 7200
            },
            status=200
        )

        result = feishu_client.authenticate()

        assert result is True
        assert feishu_client.access_token == "test_token_123"
        assert feishu_client.token_expires_at > 0

    @responses.activate
    def test_authenticate_failure(self, feishu_client):
        """Test authentication failure"""
        responses.add(
            responses.POST,
            f"{FeishuClient.AUTH_URL}",
            json={
                "code": 1,
                "msg": "Invalid credentials"
            },
            status=200
        )

        result = feishu_client.authenticate()

        assert result is False
        assert feishu_client.access_token is None

    @responses.activate
    def test_create_table(self, feishu_client):
        """Test table creation"""
        # Mock authentication
        feishu_client.access_token = "test_token"
        feishu_client.token_expires_at = datetime.now().timestamp() + 3600

        # Mock create table response
        responses.add(
            responses.POST,
            f"{FeishuClient.BITABLE_URL}/apps",
            json={
                "code": 0,
                "data": {
                    "app": {
                        "app_token": "bascn1234567890"
                    }
                }
            },
            status=200
        )

        # Mock table list response
        responses.add(
            responses.GET,
            f"{FeishuClient.BITABLE_URL}/apps/bascn1234567890/tables",
            json={
                "code": 0,
                "data": {
                    "items": [
                        {
                            "table_id": "tbltest1234567890"
                        }
                    ]
                }
            },
            status=200
        )

        # Mock field creation responses (for _setup_custom_fields)
        responses.add(
            responses.POST,
            f"{FeishuClient.BITABLE_URL}/apps/bascn1234567890/tables/tbltest1234567890/fields",
            json={"code": 0, "data": {"field_id": "fldtest1"}},
            status=200
        )

        test_fields = [
            {'field_name': 'Test Field 1', 'field_type': 1},  # Text
            {'field_name': 'Test Field 2', 'field_type': 2}   # Number
        ]
        result = feishu_client.create_table("Test Table", test_fields)
        app_token = result.get('table_token') if result.get('success') else None

        assert result['success'] is True
        assert result['table_token'] == "bascn1234567890"
        assert result['table_id'] == "tbltest1234567890"

    @responses.activate
    def test_setup_schema(self, feishu_client):
        """Test schema setup"""
        # Mock authentication
        feishu_client.access_token = "test_token"
        feishu_client.token_expires_at = datetime.now().timestamp() + 3600

        app_token = "bascn1234567890"

        # Mock get tables response
        responses.add(
            responses.GET,
            f"{FeishuClient.BITABLE_URL}/apps/{app_token}/tables",
            json={
                "code": 0,
                "data": {
                    "items": [
                        {"table_id": "tbl123456"}
                    ]
                }
            },
            status=200
        )

        # Mock create fields responses (for each field)
        for i in range(20):  # Approximate number of fields
            responses.add(
                responses.POST,
                f"{FeishuClient.BITABLE_URL}/apps/{app_token}/tables/tbl123456/fields",
                json={
                    "code": 0,
                    "data": {
                        "field": {
                            "field_id": f"fld_{i}"
                        }
                    }
                },
                status=200
            )

        result = feishu_client.setup_schema(app_token)

        assert result is True
        assert feishu_client.current_table_id == "tbl123456"

    def test_convert_to_feishu_record(self, feishu_client):
        """Test record format conversion"""
        local_record = {
            "article_id": "art123",
            "title": "Test Article",
            "publish_date": "2024-09-15",
            "read_count": 1000,
            "like_count": 50,
            "share_count": 20,
            "collect_count": 10,
            "delivery_rate": 85.5,
            "completion_rate": 60.2,
            "first_share_rate": 5.5,
            "first_share_count": 55,
            "next_day_share_ratio": 12.3,
            "next_day_share_count": 123,
            "next_day_like_count": 45,
            "article_url": "https://example.com/article"
        }

        feishu_record = feishu_client._convert_to_feishu_record(local_record, "tbl123")

        assert feishu_record["文章标题"] == "Test Article"
        assert feishu_record["文章ID"] == "art123"
        assert feishu_record["阅读量"] == 1000
        assert feishu_record["点赞量"] == 50
        assert 0.85 < feishu_record["送达率"] < 0.86  # Converted to 0-1 range
        assert feishu_record["月份"] == "2024-09"
        assert feishu_record["文章链接"]["link"] == "https://example.com/article"

    @responses.activate
    def test_bulk_sync(self, feishu_client):
        """Test bulk synchronization"""
        # Mock authentication
        feishu_client.access_token = "test_token"
        feishu_client.token_expires_at = datetime.now().timestamp() + 3600

        app_token = "bascn1234567890"
        table_id = "tbl123456"

        # Mock batch create response
        responses.add(
            responses.POST,
            f"{FeishuClient.BITABLE_URL}/apps/{app_token}/tables/{table_id}/records/batch_create",
            json={
                "code": 0,
                "data": {
                    "records": [
                        {"record_id": "rec1"},
                        {"record_id": "rec2"}
                    ]
                }
            },
            status=200
        )

        records = [
            {"article_id": "art1", "title": "Article 1", "read_count": 100},
            {"article_id": "art2", "title": "Article 2", "read_count": 200}
        ]

        result = feishu_client.bulk_sync(app_token, table_id, records, batch_size=10)

        assert result["success"] is True
        assert result["synced_records"] == 2
        assert result["failed_records"] == 0


class TestDataSync:
    """Test cases for DataSync"""

    @pytest.fixture
    def setup_test_db(self):
        """Create a test database with sample data"""
        temp_dir = tempfile.mkdtemp()
        db_path = Path(temp_dir) / "test.db"

        # Create and populate test database
        conn = sqlite3.connect(db_path)

        # Create articles table
        conn.execute("""
            CREATE TABLE articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                article_id TEXT UNIQUE,
                title TEXT,
                publish_date TEXT,
                read_count INTEGER,
                like_count INTEGER,
                share_count INTEGER,
                collect_count INTEGER,
                delivery_rate REAL,
                completion_rate REAL,
                first_share_rate REAL,
                first_share_count INTEGER,
                next_day_share_ratio REAL,
                next_day_share_count INTEGER,
                next_day_like_count INTEGER,
                is_validated INTEGER DEFAULT 1,
                is_cleaned INTEGER DEFAULT 1,
                last_updated TEXT
            )
        """)

        # Insert test data
        test_articles = [
            ("art1", "Article 1", "2024-09-01", 1000, 50, 20, 10, 85.5, 60.2, 5.5, 55, 12.3, 123, 45),
            ("art2", "Article 2", "2024-09-02", 2000, 100, 40, 20, 90.0, 65.0, 6.0, 60, 15.0, 150, 60),
            ("art3", "Article 3", "2024-08-30", 1500, 75, 30, 15, 87.5, 62.5, 5.8, 58, 13.5, 135, 52)
        ]

        for article in test_articles:
            conn.execute("""
                INSERT INTO articles (article_id, title, publish_date, read_count, like_count,
                                     share_count, collect_count, delivery_rate, completion_rate,
                                     first_share_rate, first_share_count, next_day_share_ratio,
                                     next_day_share_count, next_day_like_count, last_updated)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (*article, get_timestamp()))

        conn.commit()
        conn.close()

        yield db_path, temp_dir

        # Cleanup
        import shutil
        shutil.rmtree(temp_dir)

    @pytest.fixture
    def data_sync(self, setup_test_db):
        """Create a DataSync instance with test database"""
        db_path, temp_dir = setup_test_db

        # Mock LocalStorage
        storage = LocalStorage()
        storage.db_path = db_path
        storage.data_dir = Path(temp_dir)

        # Mock FeishuClient
        feishu_client = Mock(spec=FeishuClient)
        feishu_client.authenticate.return_value = True
        feishu_client.create_table.return_value = {
            "success": True,
            "table_token": "test_app_token",
            "table_id": "test_table_id"
        }
        feishu_client.setup_schema.return_value = True
        feishu_client.current_table_id = "test_table_id"
        feishu_client.get_table_url.return_value = "https://feishu.cn/base/test_app_token"
        feishu_client._get_existing_records.return_value = []
        feishu_client.bulk_sync.return_value = {
            "success": True,
            "synced_records": 2,
            "failed_records": 0
        }

        data_sync = DataSync(feishu_client, storage)
        data_sync.sync_state_file = Path(temp_dir) / "sync_state.json"
        data_sync.table_mapping_file = Path(temp_dir) / "table_mapping.json"

        return data_sync

    def test_fetch_local_records(self, data_sync):
        """Test fetching records from local database"""
        # Test fetching all records
        records = data_sync._fetch_local_records()
        assert len(records) == 3

        # Test with date filter
        records = data_sync._fetch_local_records("2024-09")
        assert len(records) == 2

        # Test with last_30_days filter
        records = data_sync._fetch_local_records("last_30_days")
        # Results depend on current date, but should work without error

    def test_classify_records(self, data_sync):
        """Test record classification"""
        local_records = [
            {"article_id": "art1", "title": "Article 1", "read_count": 100},
            {"article_id": "art2", "title": "Article 2", "read_count": 200},
            {"article_id": "art3", "title": "Article 3", "read_count": 300}
        ]

        existing_records = {
            "art1": {
                "record_id": "rec1",
                "fields": {
                    "文章ID": "art1",
                    "阅读量": 100
                }
            }
        }

        new, update, conflicts = data_sync._classify_records(local_records, existing_records)

        assert len(new) == 2  # art2 and art3
        assert len(update) == 0  # art1 has same values
        assert len(conflicts) == 0

    def test_handle_conflicts(self, data_sync):
        """Test conflict resolution"""
        conflicts = [
            {
                "local": {"article_id": "art1", "read_count": 1000},
                "remote": {"fields": {"文章ID": "art1", "阅读量": 900}},
                "article_id": "art1"
            }
        ]

        # Test LOCAL_WINS strategy
        data_sync.conflict_strategy = "local_wins"
        resolved = data_sync.handle_conflicts(conflicts)
        assert len(resolved) == 1
        assert resolved[0]["read_count"] == 1000

    def test_sync_to_feishu(self, data_sync):
        """Test complete sync process"""
        result = data_sync.sync_to_feishu(
            date_filter="2024-09",
            create_new_table=True
        )

        assert result["success"] is True
        assert result["total_records"] == 2
        assert result["synced_records"] == 2
        assert "table_url" in result
        assert data_sync.feishu_client.create_table.called
        assert data_sync.feishu_client.setup_schema.called

    def test_retry_failed_records(self, data_sync):
        """Test retry mechanism for failed records"""
        # Create sync_status table with failed record
        conn = sqlite3.connect(data_sync.local_storage.db_path)
        conn.execute("""
            CREATE TABLE sync_status (
                record_id TEXT PRIMARY KEY,
                sync_status TEXT,
                last_sync_time TEXT,
                sync_details TEXT,
                error_message TEXT
            )
        """)
        conn.execute("""
            INSERT INTO sync_status (record_id, sync_status)
            VALUES ('art1', 'failed')
        """)
        conn.commit()
        conn.close()

        result = data_sync.retry_failed_records()

        assert "retried_count" in result
        assert result["retried_count"] == 1

    def test_get_sync_statistics(self, data_sync):
        """Test sync statistics retrieval"""
        stats = data_sync.get_sync_statistics()

        assert "sync_status_counts" in stats
        assert "last_sync_time" in stats
        assert "current_table" in stats
        assert "sync_state" in stats
        assert "table_history_count" in stats


class TestEndToEndIntegration:
    """End-to-end integration tests"""

    @pytest.fixture
    def setup_integration(self):
        """Setup for integration testing"""
        temp_dir = tempfile.mkdtemp()

        # Create test database
        db_path = Path(temp_dir) / "test.db"
        conn = sqlite3.connect(db_path)

        # Create articles table with comprehensive data
        conn.execute("""
            CREATE TABLE articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                article_id TEXT UNIQUE,
                title TEXT,
                publish_date TEXT,
                read_count INTEGER,
                like_count INTEGER,
                share_count INTEGER,
                collect_count INTEGER,
                delivery_rate REAL,
                completion_rate REAL,
                first_share_rate REAL,
                first_share_count INTEGER,
                next_day_share_ratio REAL,
                next_day_share_count INTEGER,
                next_day_like_count INTEGER,
                article_url TEXT,
                is_validated INTEGER DEFAULT 1,
                is_cleaned INTEGER DEFAULT 1,
                last_updated TEXT
            )
        """)

        # Insert comprehensive test data
        test_data = []
        for i in range(150):  # 150 records to test batch processing
            month = "09" if i < 75 else "08"
            test_data.append((
                f"art_{i:03d}",
                f"Test Article {i}",
                f"2024-{month}-{(i % 28) + 1:02d}",
                1000 + i * 10,
                50 + i,
                20 + i // 2,
                10 + i // 3,
                85.0 + (i % 10) / 2,
                60.0 + (i % 15) / 3,
                5.0 + (i % 5) / 10,
                50 + i // 2,
                10.0 + (i % 8) / 4,
                100 + i,
                40 + i // 3,
                f"https://example.com/article_{i}",
                get_timestamp()
            ))

        conn.executemany("""
            INSERT INTO articles (article_id, title, publish_date, read_count, like_count,
                                 share_count, collect_count, delivery_rate, completion_rate,
                                 first_share_rate, first_share_count, next_day_share_ratio,
                                 next_day_share_count, next_day_like_count, article_url, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, test_data)

        conn.commit()
        conn.close()

        yield db_path, temp_dir

        # Cleanup
        import shutil
        shutil.rmtree(temp_dir)

    @patch('src.feishu_client.requests')
    def test_full_sync_workflow(self, mock_requests, setup_integration):
        """Test complete sync workflow with large dataset"""
        db_path, temp_dir = setup_integration

        # Setup mock responses
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "code": 0,
            "tenant_access_token": "test_token",
            "expire": 7200,
            "data": {
                "app": {"app_token": "test_app_token"},
                "items": [{"table_id": "test_table_id"}],
                "field": {"field_id": "test_field_id"},
                "records": [{"record_id": f"rec_{i}"} for i in range(100)]
            }
        }
        mock_requests.post.return_value = mock_response
        mock_requests.get.return_value = mock_response

        # Create components
        storage = LocalStorage()
        storage.db_path = db_path
        storage.data_dir = Path(temp_dir)

        feishu_client = FeishuClient(app_id="test_id", app_secret="test_secret")
        data_sync = DataSync(feishu_client, storage)
        data_sync.sync_state_file = Path(temp_dir) / "sync_state.json"
        data_sync.table_mapping_file = Path(temp_dir) / "table_mapping.json"

        # Perform full sync
        result = data_sync.sync_to_feishu(create_new_table=True)

        assert result["success"] is True
        assert result["total_records"] == 150
        # Verify batch processing was used (default batch size is 100)
        assert mock_requests.post.call_count > 1

    @patch('src.feishu_client.requests')
    def test_incremental_sync_with_conflicts(self, mock_requests, setup_integration):
        """Test incremental sync with conflict handling"""
        db_path, temp_dir = setup_integration

        # Mock responses for existing records
        mock_response = Mock()
        mock_response.status_code = 200

        # Simulate existing records with different values
        existing_records = [
            {
                "record_id": f"rec_{i}",
                "fields": {
                    "文章ID": f"art_{i:03d}",
                    "阅读量": 900 + i * 10,  # Different from local
                    "数据更新时间": int(datetime.now().timestamp() * 1000)
                }
            }
            for i in range(10)
        ]

        mock_response.json.side_effect = [
            {"code": 0, "tenant_access_token": "test_token", "expire": 7200},
            {"code": 0, "data": {"items": existing_records, "has_more": False}},
            {"code": 0, "data": {"records": [{"record_id": f"rec_{i}"} for i in range(10)]}}
        ]
        mock_requests.post.return_value = mock_response
        mock_requests.get.return_value = mock_response
        mock_requests.put.return_value = mock_response

        # Create components
        storage = LocalStorage()
        storage.db_path = db_path
        storage.data_dir = Path(temp_dir)

        feishu_client = FeishuClient(app_id="test_id", app_secret="test_secret")
        data_sync = DataSync(feishu_client, storage)
        data_sync.conflict_strategy = "newest_wins"

        # Perform incremental sync
        result = data_sync.sync_to_feishu(date_filter="2024-09")

        assert "conflicts_resolved" in result
        # Should have processed conflicts


def test_import_modules():
    """Test that all modules can be imported"""
    from src.feishu_client import FeishuClient
    from src.data_sync import DataSync
    from src.main_feishu_sync import sync_data_to_feishu, verify_feishu_connection

    assert FeishuClient is not None
    assert DataSync is not None
    assert sync_data_to_feishu is not None
    assert verify_feishu_connection is not None


@pytest.mark.skipif(
    not os.getenv("FEISHU_APP_ID") or not os.getenv("FEISHU_APP_SECRET"),
    reason="Feishu credentials not configured"
)
def test_real_feishu_connection():
    """Test real Feishu API connection (requires credentials)"""
    client = FeishuClient()
    result = client.authenticate()
    assert result is True
    assert client.access_token is not None