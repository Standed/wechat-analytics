"""
Tests for LocalStorage class
"""
import pytest
import sqlite3
import tempfile
import json
from pathlib import Path
from unittest.mock import patch, Mock
import pandas as pd

from src.local_storage import LocalStorage


class TestLocalStorage:
    """Test cases for LocalStorage class"""

    @pytest.fixture
    def temp_db_path(self):
        """Create temporary database path for testing"""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            temp_path = Path(f.name)
        yield temp_path
        # Cleanup
        if temp_path.exists():
            temp_path.unlink()

    @pytest.fixture
    def local_storage(self, temp_db_path):
        """Create LocalStorage instance with temporary database"""
        return LocalStorage(db_path=temp_db_path)

    @pytest.fixture
    def sample_article_data(self):
        """Sample article data for testing"""
        return [
            {
                "title": "Test Article 1",
                "article_id": "test_123",
                "article_url": "https://mp.weixin.qq.com/s/test123",
                "publish_date": "2024-09-20",
                "read_count": 1000,
                "like_count": 50,
                "share_count": 25,
                "comment_count": 10,
                "collect_count": 5,
                "avg_read_time": 120.5,
                "completion_rate": 85.0,
                "delivery_rate": 95.0,
                "bounce_rate": 15.0,
                "first_share_count": 20,
                "first_share_rate": 2.0,
                "next_day_share_ratio": 5.0,
                "next_day_share_count": 5,
                "next_day_like_count": 10,
                "viral_coefficient": 0.025,
                "read_time_distribution": {"0-30s": 30, "30-60s": 40, "60s+": 30},
                "peak_read_hour": 20,
                "engagement_decay_rate": 0.1,
                "extraction_time": "2024-09-20T10:00:00",
                "validation_time": "2024-09-20T10:00:01",
                "cleaning_time": "2024-09-20T10:00:02",
                "data_source": "wechat_mp_backend",
                "extractor_version": "2.0.0",
                "is_validated": True,
                "is_cleaned": True
            },
            {
                "title": "Test Article 2",
                "article_id": "test_456",
                "article_url": "https://mp.weixin.qq.com/s/test456",
                "publish_date": "2024-09-19",
                "read_count": 500,
                "like_count": 25,
                "share_count": 10,
                "comment_count": 5,
                "collect_count": 2,
                "avg_read_time": 90.0,
                "completion_rate": 70.0,
                "delivery_rate": 90.0,
                "bounce_rate": 30.0,
                "first_share_count": 8,
                "first_share_rate": 1.6,
                "next_day_share_ratio": 2.0,
                "next_day_share_count": 2,
                "next_day_like_count": 5,
                "viral_coefficient": 0.02,
                "read_time_distribution": {"0-30s": 40, "30-60s": 35, "60s+": 25},
                "peak_read_hour": 19,
                "engagement_decay_rate": 0.2,
                "extraction_time": "2024-09-20T10:00:00",
                "validation_time": "2024-09-20T10:00:01",
                "cleaning_time": "2024-09-20T10:00:02",
                "data_source": "wechat_mp_backend",
                "extractor_version": "2.0.0",
                "is_validated": True,
                "is_cleaned": True
            }
        ]

    @pytest.fixture
    def sample_account_info(self):
        """Sample account information for testing"""
        return {
            "nickname": "Test WeChat Account",
            "login_time": "2024-09-20T10:00:00",
            "login_url": "https://mp.weixin.qq.com/cgi-bin/home",
            "is_authenticated": True
        }

    def test_database_initialization(self, local_storage, temp_db_path):
        """Test that database is properly initialized"""
        assert temp_db_path.exists()

        # Check that tables were created
        with sqlite3.connect(temp_db_path) as conn:
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]

            expected_tables = ['articles', 'account_info', 'extraction_logs']
            for table in expected_tables:
                assert table in tables

    def test_save_to_sqlite_success(self, local_storage, sample_article_data, sample_account_info):
        """Test successful saving of article data to SQLite"""
        result = local_storage.save_to_sqlite(sample_article_data, sample_account_info)

        assert result["success"] is True
        assert result["total_articles"] == 2
        assert result["new_articles"] == 2
        assert result["updated_articles"] == 0
        assert result["duplicates_skipped"] == 0
        assert len(result["errors"]) == 0

    def test_save_to_sqlite_empty_data(self, local_storage):
        """Test saving empty data"""
        result = local_storage.save_to_sqlite([])

        assert result["success"] is False
        assert "No data provided" in result["message"]

    def test_save_to_sqlite_duplicate_detection(self, local_storage, sample_article_data):
        """Test duplicate detection and handling"""
        # Save data first time
        result1 = local_storage.save_to_sqlite(sample_article_data)
        assert result1["new_articles"] == 2

        # Save same data again
        result2 = local_storage.save_to_sqlite(sample_article_data)
        assert result2["duplicates_skipped"] == 2
        assert result2["new_articles"] == 0

    def test_save_to_sqlite_update_existing(self, local_storage, sample_article_data):
        """Test updating existing articles with new data"""
        # Save initial data
        local_storage.save_to_sqlite(sample_article_data)

        # Modify data (same article_id but different metrics)
        updated_data = sample_article_data.copy()
        updated_data[0]["read_count"] = 2000  # Changed read count
        updated_data[0]["like_count"] = 100   # Changed like count

        # Save updated data
        result = local_storage.save_to_sqlite(updated_data)

        assert result["updated_articles"] == 1
        assert result["new_articles"] == 1  # Second article is unchanged

        # Verify the update in database
        with sqlite3.connect(local_storage.db_path) as conn:
            cursor = conn.execute("SELECT read_count, like_count FROM articles WHERE article_id = ?", ("test_123",))
            row = cursor.fetchone()
            assert row[0] == 2000  # Updated read count
            assert row[1] == 100   # Updated like count

    def test_generate_data_hash(self, local_storage, sample_article_data):
        """Test data hash generation for duplicate detection"""
        article = sample_article_data[0]
        hash1 = local_storage._generate_data_hash(article)

        # Same data should generate same hash
        hash2 = local_storage._generate_data_hash(article)
        assert hash1 == hash2

        # Modified data should generate different hash
        modified_article = article.copy()
        modified_article["read_count"] = 9999
        hash3 = local_storage._generate_data_hash(modified_article)
        assert hash1 != hash3

    def test_export_to_csv(self, local_storage, sample_article_data, temp_db_path):
        """Test CSV export functionality"""
        # Save some data first
        local_storage.save_to_sqlite(sample_article_data)

        # Export to CSV
        csv_path = local_storage.export_to_csv()

        assert csv_path.exists()
        assert csv_path.suffix == '.csv'

        # Verify CSV content
        df = pd.read_csv(csv_path)
        assert len(df) == 2
        assert 'title' in df.columns
        assert 'read_count' in df.columns
        assert df.iloc[0]['title'] == 'Test Article 1'

        # Cleanup
        csv_path.unlink()

    def test_export_to_csv_with_filter(self, local_storage, sample_article_data):
        """Test CSV export with date filter"""
        # Save some data first
        local_storage.save_to_sqlite(sample_article_data)

        # Export with date filter
        csv_path = local_storage.export_to_csv(date_filter="2024-09")

        assert csv_path.exists()

        # Verify filtered content
        df = pd.read_csv(csv_path)
        assert len(df) == 2  # Both articles from September 2024

        # Cleanup
        csv_path.unlink()

    def test_export_to_excel(self, local_storage, sample_article_data):
        """Test Excel export functionality"""
        # Save some data first
        local_storage.save_to_sqlite(sample_article_data)

        # Export to Excel
        excel_path = local_storage.export_to_excel()

        assert excel_path.exists()
        assert excel_path.suffix == '.xlsx'

        # Verify Excel content
        with pd.ExcelFile(excel_path) as xls:
            # Check that multiple sheets exist
            assert 'Articles' in xls.sheet_names
            assert 'Summary' in xls.sheet_names
            assert 'Monthly Stats' in xls.sheet_names

            # Check Articles sheet
            articles_df = pd.read_excel(xls, sheet_name='Articles')
            assert len(articles_df) == 2

            # Check Summary sheet
            summary_df = pd.read_excel(xls, sheet_name='Summary')
            assert len(summary_df) == 1
            assert summary_df.iloc[0]['total_articles'] == 2

        # Cleanup
        excel_path.unlink()

    def test_handle_duplicates_delete_strategy(self, local_storage, sample_article_data):
        """Test duplicate handling with delete strategy"""
        # Create duplicate data (same title and date)
        duplicate_data = sample_article_data[0].copy()
        duplicate_data["article_id"] = "different_id"  # Different ID but same title/date

        # Save original and duplicate
        local_storage.save_to_sqlite([sample_article_data[0]])
        local_storage.save_to_sqlite([duplicate_data])

        # Handle duplicates with delete strategy
        result = local_storage.handle_duplicates(strategy="delete")

        assert result["duplicates_found"] >= 1
        assert result["duplicates_processed"] >= 1
        assert result["strategy_used"] == "delete"

        # Verify that only one record remains
        with sqlite3.connect(local_storage.db_path) as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM articles WHERE title = ?", (sample_article_data[0]["title"],))
            count = cursor.fetchone()[0]
            assert count == 1

    def test_handle_duplicates_update_strategy(self, local_storage, sample_article_data):
        """Test duplicate handling with update strategy"""
        # Create duplicate with higher metrics
        duplicate_data = sample_article_data[0].copy()
        duplicate_data["article_id"] = "different_id"
        duplicate_data["read_count"] = 5000  # Higher than original

        # Save original and duplicate
        local_storage.save_to_sqlite([sample_article_data[0]])
        local_storage.save_to_sqlite([duplicate_data])

        # Handle duplicates with update strategy
        result = local_storage.handle_duplicates(strategy="update")

        assert result["duplicates_found"] >= 1
        assert result["strategy_used"] == "update"

        # Verify that metrics were updated to maximum values
        with sqlite3.connect(local_storage.db_path) as conn:
            cursor = conn.execute("SELECT read_count FROM articles WHERE title = ?", (sample_article_data[0]["title"],))
            read_count = cursor.fetchone()[0]
            assert read_count == 5000  # Should be updated to higher value

    def test_get_statistics(self, local_storage, sample_article_data):
        """Test database statistics generation"""
        # Save some data first
        local_storage.save_to_sqlite(sample_article_data)

        # Get statistics
        stats = local_storage.get_statistics()

        assert stats["total_articles"] == 2
        assert stats["total_reads"] == 1500  # 1000 + 500
        assert stats["total_likes"] == 75    # 50 + 25
        assert stats["total_shares"] == 35   # 25 + 10
        assert stats["avg_reads"] == 750.0   # (1000 + 500) / 2
        assert "database_size" in stats

    def test_get_statistics_with_date_filter(self, local_storage, sample_article_data):
        """Test statistics with date filter"""
        # Save some data first
        local_storage.save_to_sqlite(sample_article_data)

        # Get statistics for specific month
        stats = local_storage.get_statistics(date_filter="2024-09")

        assert stats["total_articles"] == 2
        assert stats["total_reads"] == 1500

    def test_save_account_info(self, local_storage, sample_account_info):
        """Test saving account information"""
        # This is tested implicitly in save_to_sqlite, but test directly
        with sqlite3.connect(local_storage.db_path) as conn:
            local_storage._save_account_info(conn, sample_account_info)

            # Verify account info was saved
            cursor = conn.execute("SELECT nickname, is_authenticated FROM account_info")
            row = cursor.fetchone()
            assert row[0] == "Test WeChat Account"
            assert row[1] == 1  # True as integer

    def test_log_extraction_summary(self, local_storage, sample_account_info):
        """Test extraction summary logging"""
        results = {
            "total_articles": 10,
            "new_articles": 8,
            "updated_articles": 2,
            "errors": ["Some error"]
        }

        with sqlite3.connect(local_storage.db_path) as conn:
            local_storage._log_extraction_summary(conn, results, sample_account_info)

            # Verify log was saved
            cursor = conn.execute("SELECT total_articles_found, account_nickname FROM extraction_logs")
            row = cursor.fetchone()
            assert row[0] == 10
            assert row[1] == "Test WeChat Account"

    def test_insert_article(self, local_storage, sample_article_data):
        """Test direct article insertion"""
        article = sample_article_data[0]
        data_hash = local_storage._generate_data_hash(article)

        with sqlite3.connect(local_storage.db_path) as conn:
            local_storage._insert_article(conn, article, data_hash)

            # Verify article was inserted
            cursor = conn.execute("SELECT title, data_hash FROM articles WHERE article_id = ?", (article["article_id"],))
            row = cursor.fetchone()
            assert row[0] == article["title"]
            assert row[1] == data_hash

    def test_update_article(self, local_storage, sample_article_data):
        """Test direct article update"""
        article = sample_article_data[0]
        data_hash = local_storage._generate_data_hash(article)

        with sqlite3.connect(local_storage.db_path) as conn:
            # Insert first
            local_storage._insert_article(conn, article, data_hash)

            # Get the inserted ID
            cursor = conn.execute("SELECT id FROM articles WHERE article_id = ?", (article["article_id"],))
            article_id = cursor.fetchone()[0]

            # Update the article
            updated_article = article.copy()
            updated_article["read_count"] = 9999
            new_hash = local_storage._generate_data_hash(updated_article)

            local_storage._update_article(conn, article_id, updated_article, new_hash)

            # Verify update
            cursor = conn.execute("SELECT read_count, data_hash FROM articles WHERE id = ?", (article_id,))
            row = cursor.fetchone()
            assert row[0] == 9999
            assert row[1] == new_hash

    def test_error_handling_invalid_data(self, local_storage):
        """Test error handling with invalid data"""
        # Test with invalid data structure
        invalid_data = [{"incomplete": "data"}]

        result = local_storage.save_to_sqlite(invalid_data)

        assert result["success"] is True  # Should still succeed
        assert len(result["errors"]) > 0  # But should have errors

    @patch('sqlite3.connect')
    def test_database_connection_error(self, mock_connect, temp_db_path):
        """Test handling of database connection errors"""
        mock_connect.side_effect = sqlite3.Error("Connection failed")

        with pytest.raises(sqlite3.Error):
            LocalStorage(db_path=temp_db_path)

    def test_database_file_permissions(self, local_storage, sample_article_data):
        """Test that database file is created with proper permissions"""
        local_storage.save_to_sqlite(sample_article_data)

        # Check that file exists and is readable
        assert local_storage.db_path.exists()
        assert local_storage.db_path.is_file()

        # Test that we can read from it
        with sqlite3.connect(local_storage.db_path) as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM articles")
            count = cursor.fetchone()[0]
            assert count == 2