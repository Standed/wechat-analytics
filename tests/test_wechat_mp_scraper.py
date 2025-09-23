"""
Tests for WeChat Official Account MP scraper functionality
"""
import pytest
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

from src.wechat_mp_scraper import WeChatMPScraper
from src.browser_manager import test_mp_access
from src.utils import setup_logging
from config.settings import WeChatConfig, DataConfig


class TestWeChatMPScraperUnit:
    """Unit tests for MP scraper without requiring actual WeChat access"""

    def test_scraper_initialization(self):
        """Test MP scraper can be initialized"""
        scraper = WeChatMPScraper()
        assert scraper.browser_manager is not None
        assert scraper.is_logged_in is False
        assert scraper.account_info is None

    @pytest.mark.asyncio
    async def test_scraper_setup_cleanup(self, mock_env_vars):
        """Test scraper setup and cleanup"""
        scraper = WeChatMPScraper()

        # Mock browser manager methods
        scraper.browser_manager.setup = AsyncMock()
        scraper.browser_manager.cleanup = AsyncMock()

        await scraper.setup()
        scraper.browser_manager.setup.assert_called_once()

        await scraper.cleanup()
        scraper.browser_manager.cleanup.assert_called_once()

    @pytest.mark.asyncio
    async def test_context_manager(self, mock_env_vars):
        """Test scraper as context manager"""
        scraper = WeChatMPScraper()
        scraper.browser_manager.setup = AsyncMock()
        scraper.browser_manager.cleanup = AsyncMock()

        async with scraper:
            pass

        scraper.browser_manager.setup.assert_called_once()
        scraper.browser_manager.cleanup.assert_called_once()

    @pytest.mark.asyncio
    async def test_extract_article_metrics(self, mock_env_vars):
        """Test article metrics extraction logic"""
        scraper = WeChatMPScraper()

        # Mock article element
        mock_element = MagicMock()

        # Mock metric elements
        read_elem = MagicMock()
        read_elem.text_content = AsyncMock(return_value="1,234")
        mock_element.query_selector = AsyncMock(return_value=read_elem)

        metrics = await scraper._extract_article_metrics(mock_element)

        assert isinstance(metrics, dict)
        assert "read_count" in metrics
        assert "like_count" in metrics
        assert "share_count" in metrics
        assert "comment_count" in metrics

    @pytest.mark.asyncio
    async def test_extract_single_article_data(self, mock_env_vars):
        """Test single article data extraction"""
        scraper = WeChatMPScraper()

        # Mock article element
        mock_element = MagicMock()

        # Mock title element
        title_elem = MagicMock()
        title_elem.text_content = AsyncMock(return_value="Test Article Title")

        # Mock date element
        date_elem = MagicMock()
        date_elem.text_content = AsyncMock(return_value="2024-09-20")

        def mock_query_selector(selector):
            if "title" in selector:
                return AsyncMock(return_value=title_elem)
            elif "date" in selector:
                return AsyncMock(return_value=date_elem)
            return AsyncMock(return_value=None)

        mock_element.query_selector = mock_query_selector

        # Mock metrics extraction
        scraper._extract_article_metrics = AsyncMock(return_value={
            "read_count": 1000,
            "like_count": 50,
            "share_count": 25,
            "comment_count": 10
        })

        article_data = await scraper._extract_single_article_data(mock_element, 0)

        assert article_data is not None
        assert article_data["index"] == 0
        assert "title" in article_data
        assert "publish_date" in article_data
        assert "extraction_time" in article_data
        assert "read_count" in article_data


class TestWeChatMPScraperIntegration:
    """Integration tests that interact with actual browser but mock WeChat"""

    @pytest.mark.asyncio
    async def test_browser_setup_for_mp(self, mock_env_vars):
        """Test browser setup works for MP scraper"""
        scraper = WeChatMPScraper()

        try:
            await scraper.setup()
            assert scraper.browser_manager.browser is not None
            assert scraper.browser_manager.page is not None
        finally:
            await scraper.cleanup()

    @pytest.mark.asyncio
    async def test_mp_page_navigation_mock(self, mock_env_vars):
        """Test MP page navigation with mocked responses"""
        scraper = WeChatMPScraper()

        # Mock the browser page navigation
        mock_page = MagicMock()
        mock_page.goto = AsyncMock()
        mock_page.wait_for_selector = AsyncMock()
        mock_page.url = WeChatConfig.MP_LOGIN_URL

        scraper.browser_manager.page = mock_page

        # Mock the login process
        scraper._extract_account_info = AsyncMock()
        scraper.is_logged_in = True

        # Test login flow
        result = await scraper.login(timeout=5)

        # Verify the flow was called
        mock_page.goto.assert_called_once()
        assert scraper.is_logged_in


class TestWeChatMPConfiguration:
    """Test MP-specific configuration"""

    def test_mp_config_values(self):
        """Test MP configuration has correct values"""
        assert WeChatConfig.MP_LOGIN_URL.startswith("https://")
        assert "mp.weixin.qq.com" in WeChatConfig.MP_LOGIN_URL

        # Test MP-specific selectors exist
        selectors = WeChatConfig.SELECTORS
        assert "mp_qr_code" in selectors
        assert "mp_login_qr" in selectors
        assert "mp_user_info" in selectors
        assert "mp_article_list" in selectors

    def test_data_config_for_mp(self):
        """Test data configuration works for MP scraper"""
        assert DataConfig.DATA_DIR.exists()

        # Test that we can create article data files
        test_file = DataConfig.DATA_DIR / "test_articles.json"
        test_file.write_text('{"test": "data"}')
        assert test_file.exists()
        test_file.unlink()  # cleanup


class TestBrowserManagerMP:
    """Test browser manager MP functionality"""

    @pytest.mark.asyncio
    async def test_navigate_to_mp_with_mock(self, mock_env_vars):
        """Test navigation to MP with mocked browser"""
        from src.browser_manager import BrowserManager

        manager = BrowserManager()

        # Mock the page
        mock_page = MagicMock()
        mock_page.goto = AsyncMock()
        mock_page.wait_for_selector = AsyncMock()

        # Mock response
        mock_response = MagicMock()
        mock_response.status = 200
        mock_page.goto.return_value = mock_response

        manager.page = mock_page

        # Test MP navigation
        result = await manager.navigate_to_wechat(use_mp=True)

        # Verify MP URL was used
        mock_page.goto.assert_called_once()
        call_args = mock_page.goto.call_args
        assert WeChatConfig.MP_LOGIN_URL in str(call_args)

        assert result is True

    def test_mp_selectors_validity(self):
        """Test that MP selectors are properly formatted CSS selectors"""
        selectors = WeChatConfig.SELECTORS

        mp_selectors = {k: v for k, v in selectors.items() if k.startswith("mp_")}

        for name, selector in mp_selectors.items():
            # Basic CSS selector validation
            assert isinstance(selector, str)
            assert len(selector) > 0
            # Should start with . or # or [ or tag name
            assert any(selector.startswith(prefix) for prefix in [".", "#", "[", "a", "div", "span", "h1", "h2", "h3"])


# Manual/Integration tests that require real WeChat access
@pytest.mark.manual
class TestWeChatMPScraperManual:
    """Manual tests that require actual WeChat MP access"""

    @pytest.mark.asyncio
    async def test_mp_access_basic(self):
        """
        Manual test: Basic MP access verification
        Run with: pytest -m manual tests/test_wechat_mp_scraper.py::TestWeChatMPScraperManual::test_mp_access_basic -v
        """
        print("\n" + "="*60)
        print("MANUAL TEST: WeChat MP Access Verification")
        print("="*60)
        print("This test will:")
        print("1. Open browser and navigate to MP backend")
        print("2. Take screenshot of QR code")
        print("3. Verify page loaded correctly")
        print("-"*60)

        # Setup logging
        setup_logging(log_level="DEBUG")

        # Test MP access
        result = await test_mp_access()

        assert result, "MP access test should succeed"
        print("✓ MP access test completed successfully")

        print("\n" + "="*60)
        print("Check logs/mp_access_test.png for verification")
        print("="*60)

    @pytest.mark.asyncio
    async def test_mp_full_login_flow(self):
        """
        Manual test: Full MP login and navigation
        Run with: pytest -m manual tests/test_wechat_mp_scraper.py::TestWeChatMPScraperManual::test_mp_full_login_flow -v
        """
        print("\n" + "="*60)
        print("MANUAL TEST: WeChat MP Full Login Flow")
        print("="*60)
        print("This test will:")
        print("1. Navigate to MP backend")
        print("2. Wait for QR code scan (60 seconds)")
        print("3. Try to navigate to statistics")
        print("4. Attempt basic data extraction")
        print("-"*60)

        # Force non-headless for manual test
        import os
        os.environ["HEADLESS"] = "False"

        async with WeChatMPScraper() as scraper:
            print("✓ Scraper initialized")

            # Test login
            print("\n🔶 Starting login process...")
            login_success = await scraper.login(timeout=60)

            if login_success:
                print("✓ Login successful!")
                print(f"Account info: {scraper.account_info}")

                # Test navigation
                print("\n🔶 Testing navigation to statistics...")
                nav_success = await scraper.navigate_to_statistics()

                if nav_success:
                    print("✓ Navigation successful!")
                else:
                    print("⚠ Navigation failed, but continuing...")

                # Test basic extraction
                print("\n🔶 Testing article data extraction...")
                articles = await scraper.extract_article_data(date_range_days=7)

                print(f"✓ Extracted data for {len(articles)} articles")

                if articles:
                    print("Sample article data:")
                    for i, article in enumerate(articles[:3]):  # Show first 3
                        print(f"  {i+1}. {article.get('title', 'No title')[:50]}...")

            else:
                print("⚠ Login timeout or failed")

        print("\n" + "="*60)
        print("Manual test completed. Check logs/ for screenshots")
        print("="*60)

    @pytest.mark.asyncio
    async def test_mp_extraction_end_to_end(self):
        """
        Manual test: Complete end-to-end extraction
        Run with: pytest -m manual tests/test_wechat_mp_scraper.py::TestWeChatMPScraperManual::test_mp_extraction_end_to_end -v
        """
        print("\n" + "="*60)
        print("MANUAL TEST: End-to-End MP Extraction")
        print("="*60)

        # Force non-headless
        import os
        os.environ["HEADLESS"] = "False"

        results = await WeChatMPScraper().run_full_extraction(timeout=120)

        print("\nExtraction Results:")
        print(f"  Success: {results['success']}")
        print(f"  Login: {results['login_success']}")
        print(f"  Navigation: {results['navigation_success']}")
        print(f"  Articles: {results['articles_extracted']}")

        if results["errors"]:
            print(f"  Errors: {results['errors']}")

        if results["account_info"]:
            print(f"  Account: {results['account_info']['nickname']}")

        assert results["login_success"], "Login should succeed in manual test"

        print("\n" + "="*60)
        print("End-to-end test completed")
        print("="*60)


if __name__ == "__main__":
    # Run basic unit tests
    import sys
    import os

    # Add src to path
    sys.path.insert(0, str(Path(__file__).parent.parent))

    print("Running MP scraper tests...")
    print("\nTo run all tests:")
    print("pytest tests/test_wechat_mp_scraper.py -v")

    print("\nTo run manual tests:")
    print("pytest -m manual tests/test_wechat_mp_scraper.py -v")

    print("\nTo run specific manual test:")
    print("pytest -m manual tests/test_wechat_mp_scraper.py::TestWeChatMPScraperManual::test_mp_access_basic -v")