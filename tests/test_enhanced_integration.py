"""
Integration tests for enhanced WeChat MP scraper functionality
Tests the complete data extraction and storage pipeline
"""
import pytest
import asyncio
import tempfile
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch
import sqlite3

from src.wechat_mp_scraper import WeChatMPScraper
from src.data_extractor import DataExtractor
from src.local_storage import LocalStorage


class TestEnhancedIntegration:
    """Integration tests for enhanced functionality"""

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
    def mock_browser_manager(self):
        """Create mock browser manager"""
        manager = Mock()
        manager.setup = AsyncMock()
        manager.cleanup = AsyncMock()
        manager.page = Mock()
        manager.take_screenshot = AsyncMock()
        return manager

    @pytest.fixture
    def mock_page(self):
        """Create mock Playwright page"""
        page = Mock()
        page.goto = AsyncMock()
        page.wait_for_selector = AsyncMock()
        page.wait_for_load_state = AsyncMock()
        page.query_selector = AsyncMock()
        page.query_selector_all = AsyncMock()
        page.url = "https://mp.weixin.qq.com/cgi-bin/home"
        page.content = AsyncMock(return_value="<html>Test page content</html>")
        return page

    @pytest.fixture
    def mock_article_elements(self):
        """Create mock article elements"""
        elements = []
        for i in range(3):
            element = Mock()
            element.query_selector = AsyncMock()
            element.query_selector_all = AsyncMock()
            element.text_content = AsyncMock(return_value=f"Test Article {i+1}")
            element.get_attribute = AsyncMock()
            element.scroll_into_view_if_needed = AsyncMock()
            elements.append(element)
        return elements

    @pytest.fixture
    def sample_extracted_data(self):
        """Sample extracted article data"""
        return [
            {
                "index": 0,
                "title": "Test Article 1",
                "article_id": "test_123",
                "article_url": "https://mp.weixin.qq.com/s/test123",
                "publish_date": "2024-09-20",
                "extraction_time": "2024-09-20T10:00:00",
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
                "data_source": "wechat_mp_backend",
                "extractor_version": "2.0.0",
                "is_validated": True,
                "is_cleaned": True
            },
            {
                "index": 1,
                "title": "Test Article 2",
                "article_id": "test_456",
                "article_url": "https://mp.weixin.qq.com/s/test456",
                "publish_date": "2024-09-19",
                "extraction_time": "2024-09-20T10:00:00",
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
                "data_source": "wechat_mp_backend",
                "extractor_version": "2.0.0",
                "is_validated": True,
                "is_cleaned": True
            }
        ]

    @pytest.mark.asyncio
    async def test_scraper_initialization_with_enhanced_components(self, temp_db_path):
        """Test that scraper initializes with enhanced components"""
        with patch('src.wechat_mp_scraper.LocalStorage') as MockLocalStorage:
            MockLocalStorage.return_value = Mock()

            scraper = WeChatMPScraper()

            # Verify that local storage is initialized
            assert scraper.local_storage is not None
            MockLocalStorage.assert_called_once()

    @pytest.mark.asyncio
    async def test_setup_initializes_data_extractor(self, mock_browser_manager, mock_page):
        """Test that setup properly initializes data extractor"""
        with patch('src.wechat_mp_scraper.BrowserManager', return_value=mock_browser_manager):
            with patch('src.wechat_mp_scraper.LocalStorage'):
                scraper = WeChatMPScraper()
                mock_browser_manager.page = mock_page

                await scraper.setup()

                assert scraper.data_extractor is not None
                assert isinstance(scraper.data_extractor, DataExtractor)
                mock_browser_manager.setup.assert_called_once()

    @pytest.mark.asyncio
    async def test_enhanced_extraction_full_pipeline(self, mock_browser_manager, mock_page,
                                                   mock_article_elements, sample_extracted_data,
                                                   temp_db_path):
        """Test the complete enhanced extraction pipeline"""
        # Setup mocks
        mock_browser_manager.page = mock_page
        mock_page.query_selector_all.return_value = mock_article_elements

        with patch('src.wechat_mp_scraper.BrowserManager', return_value=mock_browser_manager):
            with patch('src.wechat_mp_scraper.LocalStorage') as MockLocalStorage:
                # Create real LocalStorage instance for testing
                mock_storage = LocalStorage(db_path=temp_db_path)
                MockLocalStorage.return_value = mock_storage

                scraper = WeChatMPScraper()
                scraper.is_logged_in = True
                scraper.account_info = {"nickname": "Test Account"}

                await scraper.setup()

                # Mock the data extractor to return sample data
                with patch.object(scraper.data_extractor, 'extract_full_metrics',
                                return_value=sample_extracted_data) as mock_extract:

                    # Mock article detection
                    with patch.object(scraper, '_detect_articles_with_fallbacks',
                                    return_value=mock_article_elements):

                        # Run enhanced extraction
                        result = await scraper.extract_enhanced_data(save_to_db=True)

                        # Verify results
                        assert result["success"] is True
                        assert result["articles_extracted"] == 2
                        assert len(result["articles"]) == 2
                        assert result["database_saved"] is True
                        assert len(result["export_files"]) == 2  # CSV + Excel

                        # Verify database contains data
                        with sqlite3.connect(temp_db_path) as conn:
                            cursor = conn.execute("SELECT COUNT(*) FROM articles")
                            count = cursor.fetchone()[0]
                            assert count == 2

                        # Verify export files were created
                        for file_path in result["export_files"]:
                            assert Path(file_path).exists()
                            # Cleanup
                            Path(file_path).unlink()

    @pytest.mark.asyncio
    async def test_enhanced_extraction_without_database_save(self, mock_browser_manager, mock_page,
                                                           mock_article_elements, sample_extracted_data):
        """Test enhanced extraction without saving to database"""
        mock_browser_manager.page = mock_page

        with patch('src.wechat_mp_scraper.BrowserManager', return_value=mock_browser_manager):
            with patch('src.wechat_mp_scraper.LocalStorage'):
                scraper = WeChatMPScraper()
                scraper.is_logged_in = True

                await scraper.setup()

                # Mock the data extractor
                with patch.object(scraper.data_extractor, 'extract_full_metrics',
                                return_value=sample_extracted_data):
                    with patch.object(scraper, '_detect_articles_with_fallbacks',
                                    return_value=mock_article_elements):

                        # Run extraction without database save
                        result = await scraper.extract_enhanced_data(save_to_db=False)

                        # Verify results
                        assert result["success"] is True
                        assert result["articles_extracted"] == 2
                        assert result["database_saved"] is False
                        assert len(result["articles"]) == 2

    @pytest.mark.asyncio
    async def test_enhanced_extraction_error_handling(self, mock_browser_manager, mock_page):
        """Test error handling in enhanced extraction"""
        mock_browser_manager.page = mock_page

        with patch('src.wechat_mp_scraper.BrowserManager', return_value=mock_browser_manager):
            with patch('src.wechat_mp_scraper.LocalStorage'):
                scraper = WeChatMPScraper()
                scraper.is_logged_in = False  # Not logged in

                await scraper.setup()

                # Should fail because not logged in
                result = await scraper.extract_enhanced_data()

                assert result["success"] is False
                assert len(result["errors"]) > 0
                assert "Must be logged in" in result["errors"][0]

    @pytest.mark.asyncio
    async def test_enhanced_extraction_no_articles_found(self, mock_browser_manager, mock_page):
        """Test handling when no articles are found"""
        mock_browser_manager.page = mock_page

        with patch('src.wechat_mp_scraper.BrowserManager', return_value=mock_browser_manager):
            with patch('src.wechat_mp_scraper.LocalStorage'):
                scraper = WeChatMPScraper()
                scraper.is_logged_in = True

                await scraper.setup()

                # Mock no articles found
                with patch.object(scraper, '_detect_articles_with_fallbacks', return_value=[]):
                    result = await scraper.extract_enhanced_data()

                    assert result["success"] is False
                    assert len(result["errors"]) > 0
                    assert "No articles found" in result["errors"][0]

    @pytest.mark.asyncio
    async def test_navigation_to_content_management(self, mock_browser_manager, mock_page):
        """Test navigation to content management"""
        mock_browser_manager.page = mock_page
        mock_element = Mock()
        mock_element.scroll_into_view_if_needed = AsyncMock()
        mock_element.click = AsyncMock()
        mock_page.wait_for_selector.return_value = mock_element

        with patch('src.wechat_mp_scraper.BrowserManager', return_value=mock_browser_manager):
            with patch('src.wechat_mp_scraper.LocalStorage'):
                scraper = WeChatMPScraper()
                scraper.is_logged_in = True

                await scraper.setup()

                # Test navigation
                result = await scraper._navigate_to_content_management()

                assert result is True
                mock_page.wait_for_selector.assert_called()
                mock_element.click.assert_called_once()

    @pytest.mark.asyncio
    async def test_data_extractor_integration(self, mock_page, mock_article_elements):
        """Test DataExtractor integration with real article elements"""
        extractor = DataExtractor(mock_page)

        # Setup mock element responses
        for i, element in enumerate(mock_article_elements):
            element.text_content.return_value = f"Test Article {i+1}"
            element.get_attribute.side_effect = lambda attr: f"test_{i}" if attr == "data-id" else None

        # Mock internal extraction methods to return realistic data
        with patch.object(extractor, '_extract_single_article_full_metrics') as mock_extract:
            mock_extract.side_effect = [
                {
                    "title": f"Article {i+1}",
                    "extraction_time": "2024-09-20T10:00:00",
                    "read_count": 1000 * (i+1),
                    "like_count": 50 * (i+1)
                }
                for i in range(len(mock_article_elements))
            ]

            # Test extraction
            result = await extractor.extract_full_metrics(mock_article_elements)

            assert len(result) == 3
            assert all(article["title"].startswith("Article") for article in result)
            assert mock_extract.call_count == 3

    def test_local_storage_integration_with_real_data(self, temp_db_path, sample_extracted_data):
        """Test LocalStorage with realistic extracted data"""
        storage = LocalStorage(db_path=temp_db_path)

        # Save data
        result = storage.save_to_sqlite(sample_extracted_data)
        assert result["success"] is True
        assert result["new_articles"] == 2

        # Test export functionality
        csv_path = storage.export_to_csv()
        excel_path = storage.export_to_excel()

        assert csv_path.exists()
        assert excel_path.exists()

        # Test statistics
        stats = storage.get_statistics()
        assert stats["total_articles"] == 2
        assert stats["total_reads"] == 1500

        # Cleanup
        csv_path.unlink()
        excel_path.unlink()

    @pytest.mark.asyncio
    async def test_end_to_end_mock_scenario(self, temp_db_path):
        """Test complete end-to-end scenario with mocked external dependencies"""

        # Create realistic mock data flow
        with patch('src.wechat_mp_scraper.BrowserManager') as MockBrowserManager:
            with patch('src.wechat_mp_scraper.LocalStorage') as MockLocalStorage:

                # Setup browser manager mock
                mock_browser = Mock()
                mock_browser.setup = AsyncMock()
                mock_browser.cleanup = AsyncMock()
                mock_browser.page = Mock()
                mock_browser.take_screenshot = AsyncMock()
                MockBrowserManager.return_value = mock_browser

                # Setup local storage with real instance
                real_storage = LocalStorage(db_path=temp_db_path)
                MockLocalStorage.return_value = real_storage

                # Create scraper and set up
                scraper = WeChatMPScraper()
                await scraper.setup()

                # Mock login state
                scraper.is_logged_in = True
                scraper.account_info = {
                    "nickname": "Integration Test Account",
                    "login_time": "2024-09-20T10:00:00"
                }

                # Mock article detection and extraction
                mock_elements = [Mock() for _ in range(2)]

                with patch.object(scraper, '_detect_articles_with_fallbacks',
                                return_value=mock_elements):
                    with patch.object(scraper.data_extractor, 'extract_full_metrics') as mock_extract:

                        # Setup extraction to return realistic data
                        mock_extract.return_value = [
                            {
                                "title": "Integration Test Article 1",
                                "article_id": "integration_test_1",
                                "extraction_time": "2024-09-20T10:00:00",
                                "read_count": 2000,
                                "like_count": 100,
                                "is_validated": True,
                                "is_cleaned": True
                            },
                            {
                                "title": "Integration Test Article 2",
                                "article_id": "integration_test_2",
                                "extraction_time": "2024-09-20T10:00:00",
                                "read_count": 1500,
                                "like_count": 75,
                                "is_validated": True,
                                "is_cleaned": True
                            }
                        ]

                        # Run the complete extraction
                        result = await scraper.extract_enhanced_data()

                        # Verify complete pipeline worked
                        assert result["success"] is True
                        assert result["articles_extracted"] == 2
                        assert result["database_saved"] is True
                        assert len(result["export_files"]) == 2

                        # Verify data is actually in database
                        with sqlite3.connect(temp_db_path) as conn:
                            cursor = conn.execute("SELECT title, read_count FROM articles")
                            rows = cursor.fetchall()
                            assert len(rows) == 2
                            assert rows[0][0] == "Integration Test Article 1"
                            assert rows[0][1] == 2000

                        # Cleanup export files
                        for file_path in result["export_files"]:
                            Path(file_path).unlink()

                await scraper.cleanup()

    def test_data_validation_and_cleaning_pipeline(self):
        """Test the data validation and cleaning pipeline"""
        from src.data_extractor import DataExtractor

        # Create extractor (page not needed for this test)
        extractor = DataExtractor(Mock())

        # Test data with various issues
        dirty_data = {
            "title": "  Article with    extra spaces  ",
            "read_count": "1,234",  # String with comma
            "completion_rate": "150%",  # Over 100%
            "delivery_rate": "-5.0",  # Negative
            "article_url": "/s/article123",  # Relative URL
            "extraction_time": "2024-09-20T10:00:00"
        }

        # Clean the data
        cleaned_data = extractor.clean_data(dirty_data)
        assert cleaned_data["title"] == "Article with extra spaces"
        assert cleaned_data["read_count"] == 1234
        assert cleaned_data["article_url"] == "https://mp.weixin.qq.com/s/article123"

        # Validate the data
        validated_data = extractor.validate_data(cleaned_data)
        assert validated_data is not None
        assert validated_data["completion_rate"] == 100.0  # Clamped to max
        assert validated_data["delivery_rate"] == 0.0      # Clamped to min
        assert validated_data["is_validated"] is True