"""
Basic browser functionality tests for WeChat automation
"""
import pytest
import asyncio
from pathlib import Path

from src.browser_manager import BrowserManager
from src.utils import setup_logging, validate_environment
from config.settings import WeChatConfig, LoggingConfig


class TestBrowserSetup:
    """Test browser initialization and basic functionality"""

    def test_environment_validation(self):
        """Test that environment is properly configured"""
        # Setup logging for tests
        setup_logging(log_level="DEBUG")

        # Validate environment
        is_valid = validate_environment()
        assert is_valid, "Environment validation failed - check prerequisites"

    @pytest.mark.asyncio
    async def test_browser_manager_initialization(self, mock_env_vars):
        """Test browser manager can be initialized"""
        browser_manager = BrowserManager()

        # Test setup
        await browser_manager.setup()
        assert browser_manager.browser is not None, "Browser should be initialized"
        assert browser_manager.context is not None, "Browser context should be created"
        assert browser_manager.page is not None, "Page should be created"

        # Test cleanup
        await browser_manager.cleanup()
        assert browser_manager.browser is None, "Browser should be cleaned up"

    @pytest.mark.asyncio
    async def test_browser_context_manager(self, mock_env_vars):
        """Test browser manager as context manager"""
        async with BrowserManager() as browser:
            assert browser.browser is not None
            assert browser.page is not None

            # Test basic page info
            info = await browser.get_page_info()
            assert isinstance(info, dict)

    @pytest.mark.asyncio
    async def test_wechat_navigation(self, mock_env_vars):
        """Test navigation to WeChat web version"""
        async with BrowserManager() as browser:
            # Navigate to WeChat
            success = await browser.navigate_to_wechat()
            assert success, "Should successfully navigate to WeChat"

            # Check page info
            info = await browser.get_page_info()
            assert info["url"] == WeChatConfig.LOGIN_URL
            assert "wx.qq.com" in info["url"]

            # Test screenshot functionality
            screenshot_path = await browser.take_screenshot()
            assert screenshot_path is not None
            assert screenshot_path.exists()

    @pytest.mark.asyncio
    async def test_page_content_detection(self, mock_env_vars):
        """Test that we can detect WeChat page elements"""
        async with BrowserManager() as browser:
            await browser.navigate_to_wechat()

            # Wait a bit for page to load
            await asyncio.sleep(2)

            page_title = await browser.page.title()
            assert page_title, "Page should have a title"

            # Check if we can find some basic elements (may vary based on WeChat's current UI)
            page_content = await browser.page.content()
            assert len(page_content) > 1000, "Page should have substantial content"

    @pytest.mark.asyncio
    async def test_anti_detection_measures(self, mock_env_vars):
        """Test that anti-detection measures are applied"""
        async with BrowserManager() as browser:
            await browser.navigate_to_wechat()

            # Test that webdriver property is hidden
            webdriver_result = await browser.page.evaluate("navigator.webdriver")
            assert webdriver_result is None or webdriver_result is False

            # Test user agent
            user_agent = await browser.page.evaluate("navigator.userAgent")
            assert "Chrome" in user_agent
            assert "HeadlessChrome" not in user_agent

            # Test that plugins are mocked
            plugins_length = await browser.page.evaluate("navigator.plugins.length")
            assert plugins_length > 0


class TestUtilityFunctions:
    """Test utility functions"""

    def test_logging_setup(self, tmp_path):
        """Test logging configuration"""
        log_file = tmp_path / "test.log"
        setup_logging(log_level="DEBUG", log_file=log_file)

        # Test that log file is created when logging occurs
        from loguru import logger
        logger.info("Test log message")

        # Give it a moment to write
        import time
        time.sleep(0.1)

        assert log_file.exists()

    def test_environment_checks(self):
        """Test environment prerequisite checks"""
        from src.utils import check_prerequisites

        checks = check_prerequisites()
        assert isinstance(checks, dict)
        assert "python_version" in checks
        assert checks["python_version"] is True  # We know we have Python 3.9+


class TestConfiguration:
    """Test configuration loading"""

    def test_browser_config_defaults(self):
        """Test browser configuration has sensible defaults"""
        from config.settings import BrowserConfig

        assert BrowserConfig.BROWSER_TYPE in ["chromium", "firefox", "webkit"]
        assert isinstance(BrowserConfig.VIEWPORT_WIDTH, int)
        assert isinstance(BrowserConfig.VIEWPORT_HEIGHT, int)
        assert BrowserConfig.USER_AGENT
        assert isinstance(BrowserConfig.LAUNCH_ARGS, list)

    def test_wechat_config(self):
        """Test WeChat configuration"""
        from config.settings import WeChatConfig

        assert WeChatConfig.LOGIN_URL.startswith("https://")
        assert "wx.qq.com" in WeChatConfig.LOGIN_URL
        assert isinstance(WeChatConfig.SELECTORS, dict)

    def test_directory_creation(self):
        """Test that required directories are created"""
        from config.settings import DATA_DIR, LOGS_DIR

        assert DATA_DIR.exists()
        assert LOGS_DIR.exists()


# Integration test that requires manual verification
@pytest.mark.manual
@pytest.mark.asyncio
async def test_full_wechat_access_manual():
    """
    Manual test for full WeChat access verification
    This test opens a browser window and waits for manual QR code scanning
    Run with: pytest -m manual tests/test_basic_browser.py::test_full_wechat_access_manual -v
    """
    print("\n" + "="*50)
    print("MANUAL TEST: WeChat Access Verification")
    print("="*50)
    print("This test will:")
    print("1. Open a browser window (non-headless)")
    print("2. Navigate to WeChat web version")
    print("3. Wait for you to scan the QR code")
    print("4. Verify successful login")
    print("-"*50)

    # Force non-headless mode for manual test
    import os
    os.environ["HEADLESS"] = "False"

    async with BrowserManager() as browser:
        print("✓ Browser initialized")

        # Navigate to WeChat
        success = await browser.navigate_to_wechat()
        assert success, "Failed to navigate to WeChat"
        print("✓ Successfully navigated to WeChat")

        # Take initial screenshot
        initial_screenshot = await browser.take_screenshot(Path("logs/manual_test_initial.png"))
        print(f"✓ Initial screenshot saved: {initial_screenshot}")

        print("\n🔶 Please scan the QR code in the browser window...")
        print("   (You have 60 seconds)")

        # Wait for login
        login_success = await browser.wait_for_login(timeout=60)

        if login_success:
            print("✓ Login successful!")

            # Take post-login screenshot
            login_screenshot = await browser.take_screenshot(Path("logs/manual_test_logged_in.png"))
            print(f"✓ Post-login screenshot saved: {login_screenshot}")

            # Get final page info
            info = await browser.get_page_info()
            print(f"✓ Final page info: {info}")

        else:
            print("⚠ Login timeout - but basic navigation worked")

        print("\n" + "="*50)
        print("Manual test completed. Check screenshots in logs/")
        print("="*50)


if __name__ == "__main__":
    # Run a quick test
    import sys
    import os

    # Add src to path for direct execution
    sys.path.insert(0, str(Path(__file__).parent.parent))

    # Run basic environment validation
    print("Running environment validation...")
    validate_environment()

    print("\nTo run full test suite:")
    print("pip install -r requirements.txt")
    print("playwright install chromium")
    print("pytest tests/test_basic_browser.py -v")

    print("\nTo run manual verification:")
    print("pytest -m manual tests/test_basic_browser.py::test_full_wechat_access_manual -v")