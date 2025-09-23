"""
Tests for DataExtractor class
"""
import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from pathlib import Path
import json

from src.data_extractor import DataExtractor


class TestDataExtractor:
    """Test cases for DataExtractor class"""

    @pytest.fixture
    def mock_page(self):
        """Create mock Playwright page"""
        page = Mock()
        page.query_selector = AsyncMock()
        page.query_selector_all = AsyncMock()
        page.evaluate = AsyncMock()
        return page

    @pytest.fixture
    def mock_element(self):
        """Create mock Playwright element"""
        element = Mock()
        element.query_selector = AsyncMock()
        element.query_selector_all = AsyncMock()
        element.text_content = AsyncMock()
        element.get_attribute = AsyncMock()
        return element

    @pytest.fixture
    def data_extractor(self, mock_page):
        """Create DataExtractor instance with mock page"""
        return DataExtractor(mock_page)

    @pytest.mark.asyncio
    async def test_extract_title_enhanced_success(self, data_extractor, mock_element):
        """Test successful title extraction"""
        # Setup mock element to return a title
        mock_element.query_selector.return_value = mock_element
        mock_element.text_content.return_value = "Test Article Title"

        result = await data_extractor._extract_title_enhanced(mock_element)

        assert result == "Test Article Title"
        mock_element.query_selector.assert_called()

    @pytest.mark.asyncio
    async def test_extract_title_enhanced_fallback(self, data_extractor, mock_element):
        """Test title extraction with fallback to text content"""
        # Setup mock to fail on specific selectors but succeed on text content
        mock_element.query_selector.return_value = None
        mock_element.text_content.return_value = "Fallback Title\nSome other text\n2024-09-20"

        result = await data_extractor._extract_title_enhanced(mock_element)

        assert result == "Fallback Title"

    @pytest.mark.asyncio
    async def test_extract_title_enhanced_unknown(self, data_extractor, mock_element):
        """Test title extraction when no title found"""
        mock_element.query_selector.return_value = None
        mock_element.text_content.return_value = ""

        result = await data_extractor._extract_title_enhanced(mock_element)

        assert result == "Unknown Title"

    @pytest.mark.asyncio
    async def test_extract_publish_date_enhanced(self, data_extractor, mock_element):
        """Test date extraction with various formats"""
        # Test with specific date format
        mock_element.query_selector.return_value = mock_element
        mock_element.text_content.return_value = "2024-09-20"

        result = await data_extractor._extract_publish_date_enhanced(mock_element)

        assert result == "2024-09-20"

    def test_normalize_date_relative(self, data_extractor):
        """Test normalization of relative dates"""
        # Test "天前" format
        result = data_extractor._normalize_date("3天前")
        # Result should be a date 3 days ago
        assert len(result) == 10  # YYYY-MM-DD format
        assert "-" in result

        # Test "小时前" format
        result = data_extractor._normalize_date("5小时前")
        assert ":" in result  # Should include time

        # Test "昨天"
        result = data_extractor._normalize_date("昨天")
        assert len(result) == 10

    def test_normalize_date_absolute(self, data_extractor):
        """Test normalization of absolute dates"""
        # Test standard format
        result = data_extractor._normalize_date("2024-09-20")
        assert result == "2024-09-20"

        # Test other formats
        result = data_extractor._normalize_date("2024/09/20")
        assert result == "2024/09/20"

    @pytest.mark.asyncio
    async def test_extract_article_id(self, data_extractor, mock_element):
        """Test article ID extraction"""
        # Test with data-id attribute
        mock_element.get_attribute.side_effect = lambda attr: "12345" if attr == "data-id" else None

        result = await data_extractor._extract_article_id(mock_element)

        assert result == "12345"

    @pytest.mark.asyncio
    async def test_extract_article_url(self, data_extractor, mock_element):
        """Test article URL extraction"""
        # Setup mock for link with href
        mock_link = Mock()
        mock_link.get_attribute = AsyncMock(return_value="https://mp.weixin.qq.com/s/article123")
        mock_element.query_selector.return_value = mock_link

        result = await data_extractor._extract_article_url(mock_element)

        assert result == "https://mp.weixin.qq.com/s/article123"

    @pytest.mark.asyncio
    async def test_extract_basic_metrics(self, data_extractor, mock_element):
        """Test extraction of basic engagement metrics"""
        # Setup mock elements for metrics
        read_element = Mock()
        read_element.text_content = AsyncMock(return_value="1,234")

        like_element = Mock()
        like_element.text_content = AsyncMock(return_value="56")

        # Mock query_selector to return appropriate elements
        def mock_query_selector(selector):
            if "read" in selector:
                return read_element
            elif "like" in selector:
                return like_element
            return None

        mock_element.query_selector.side_effect = mock_query_selector

        result = await data_extractor._extract_basic_metrics(mock_element)

        assert result["read_count"] == 1234
        assert result["like_count"] == 56
        assert result["share_count"] == 0  # Not mocked, should default to 0

    @pytest.mark.asyncio
    async def test_extract_numeric_metric_with_units(self, data_extractor, mock_element):
        """Test numeric extraction with Chinese units"""
        selectors = [".test_selector"]

        # Test "万" unit
        mock_element.query_selector.return_value = mock_element
        mock_element.text_content.return_value = "1.5万"

        result = await data_extractor._extract_numeric_metric(mock_element, selectors)

        assert result == 15000

        # Test "千" unit
        mock_element.text_content.return_value = "2.5千"

        result = await data_extractor._extract_numeric_metric(mock_element, selectors)

        assert result == 2500

    @pytest.mark.asyncio
    async def test_extract_numeric_metric_percentage(self, data_extractor, mock_element):
        """Test numeric extraction with percentages"""
        selectors = [".test_selector"]
        mock_element.query_selector.return_value = mock_element
        mock_element.text_content.return_value = "85.5%"

        result = await data_extractor._extract_numeric_metric(mock_element, selectors, is_float=True)

        assert result == 85.5

    def test_validate_data_success(self, data_extractor):
        """Test successful data validation"""
        valid_data = {
            "title": "Valid Article Title",
            "extraction_time": "2024-09-20T10:00:00",
            "read_count": 1000,
            "like_count": 50,
            "completion_rate": 85.5,
            "publish_date": "2024-09-20"
        }

        result = data_extractor.validate_data(valid_data)

        assert result is not None
        assert result["title"] == "Valid Article Title"
        assert result["is_validated"] is True
        assert "validation_time" in result

    def test_validate_data_missing_title(self, data_extractor):
        """Test validation failure with missing title"""
        invalid_data = {
            "extraction_time": "2024-09-20T10:00:00",
            "read_count": 1000
        }

        result = data_extractor.validate_data(invalid_data)

        assert result is None

    def test_validate_data_rate_clamping(self, data_extractor):
        """Test that percentage rates are clamped to 0-100"""
        data_with_invalid_rates = {
            "title": "Test Article",
            "extraction_time": "2024-09-20T10:00:00",
            "completion_rate": 150.0,  # Invalid: > 100
            "delivery_rate": -10.0     # Invalid: < 0
        }

        result = data_extractor.validate_data(data_with_invalid_rates)

        assert result is not None
        assert result["completion_rate"] == 100.0  # Clamped to max
        assert result["delivery_rate"] == 0.0      # Clamped to min

    def test_clean_data_title_cleaning(self, data_extractor):
        """Test title cleaning functionality"""
        dirty_data = {
            "title": "  Title with    extra   spaces   and <script>alert('xss')</script> ",
            "read_count": "1,234",
            "completion_rate": "85.5%"
        }

        result = data_extractor.clean_data(dirty_data)

        assert result["title"] == "Title with extra spaces and alert('xss')"
        assert result["read_count"] == 1234
        assert result["completion_rate"] == 85.5
        assert result["is_cleaned"] is True

    def test_clean_data_url_normalization(self, data_extractor):
        """Test URL cleaning and normalization"""
        data_with_urls = {
            "title": "Test Article",
            "article_url": "/s/article123"  # Relative URL
        }

        result = data_extractor.clean_data(data_with_urls)

        assert result["article_url"] == "https://mp.weixin.qq.com/s/article123"

    def test_is_valid_article_data(self, data_extractor):
        """Test article data validity checking"""
        # Valid data
        valid_data = {
            "title": "Good Article Title",
            "extraction_time": "2024-09-20T10:00:00",
            "read_count": 100
        }
        assert data_extractor._is_valid_article_data(valid_data) is True

        # Invalid: no title
        invalid_data_1 = {
            "extraction_time": "2024-09-20T10:00:00",
            "read_count": 100
        }
        assert data_extractor._is_valid_article_data(invalid_data_1) is False

        # Invalid: bad title
        invalid_data_2 = {
            "title": "Unknown Title",
            "extraction_time": "2024-09-20T10:00:00"
        }
        assert data_extractor._is_valid_article_data(invalid_data_2) is False

        # Valid: has date but no metrics
        valid_data_2 = {
            "title": "Good Title",
            "extraction_time": "2024-09-20T10:00:00",
            "publish_date": "2024-09-19",
            "read_count": 0
        }
        assert data_extractor._is_valid_article_data(valid_data_2) is True

    @pytest.mark.asyncio
    async def test_extract_full_metrics_integration(self, data_extractor, mock_element):
        """Test full metrics extraction integration"""
        # Setup mock element with comprehensive data
        mock_element.query_selector.return_value = mock_element
        mock_element.text_content.return_value = "Test Article Title"
        mock_element.get_attribute.side_effect = lambda attr: {
            "data-id": "12345",
            "href": "https://mp.weixin.qq.com/s/test"
        }.get(attr)

        # Mock the internal extraction methods
        with patch.object(data_extractor, '_extract_single_article_full_metrics') as mock_extract:
            mock_extract.return_value = {
                "title": "Test Article",
                "extraction_time": "2024-09-20T10:00:00",
                "read_count": 1000,
                "like_count": 50
            }

            # Test with single element
            article_elements = [mock_element]
            result = await data_extractor.extract_full_metrics(article_elements)

            assert len(result) == 1
            assert result[0]["title"] == "Test Article"
            mock_extract.assert_called_once()

    @pytest.mark.asyncio
    async def test_extract_full_metrics_error_handling(self, data_extractor, mock_element):
        """Test error handling in full metrics extraction"""
        # Setup mock to raise exception
        with patch.object(data_extractor, '_extract_single_article_full_metrics') as mock_extract:
            mock_extract.side_effect = Exception("Extraction failed")

            article_elements = [mock_element]
            result = await data_extractor.extract_full_metrics(article_elements)

            # Should handle error gracefully and return empty list
            assert len(result) == 0