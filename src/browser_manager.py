"""
Browser manager for WeChat automation using Playwright
"""
import asyncio
from typing import Optional, Dict, Any
from pathlib import Path

from playwright.async_api import async_playwright, Browser, BrowserContext, Page
from loguru import logger

from config.settings import BrowserConfig, WeChatConfig


class BrowserManager:
    """Manages browser lifecycle and anti-detection measures"""

    def __init__(self):
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    async def setup(self) -> None:
        """Initialize browser with anti-detection configuration"""
        try:
            logger.info("Setting up browser with anti-detection measures")

            # Initialize Playwright
            self.playwright = await async_playwright().start()

            # Get browser type
            browser_type = getattr(self.playwright, BrowserConfig.BROWSER_TYPE)

            # Launch browser with anti-detection args
            self.browser = await browser_type.launch(
                headless=BrowserConfig.HEADLESS,
                args=BrowserConfig.LAUNCH_ARGS
            )

            # Create context with stealth settings
            context_options = {
                "viewport": {
                    "width": BrowserConfig.VIEWPORT_WIDTH,
                    "height": BrowserConfig.VIEWPORT_HEIGHT
                },
                "user_agent": BrowserConfig.USER_AGENT,
                "java_script_enabled": True,
                "ignore_https_errors": True,
            }

            self.context = await self.browser.new_context(**context_options)

            # Apply additional stealth measures
            await self._apply_stealth_measures()

            # Create page
            self.page = await self.context.new_page()

            # Set default timeouts
            self.page.set_default_timeout(BrowserConfig.DEFAULT_TIMEOUT)
            self.page.set_default_navigation_timeout(BrowserConfig.NAVIGATION_TIMEOUT)

            logger.info("Browser setup completed successfully")

        except Exception as e:
            logger.error(f"Failed to setup browser: {e}")
            await self.cleanup()
            raise

    async def _apply_stealth_measures(self) -> None:
        """Apply additional anti-detection measures"""
        if not BrowserConfig.STEALTH_MODE:
            return

        # Remove automation indicators
        await self.context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined,
            });

            // Remove automation-specific properties
            delete window.cdc_adoQpoasnfa76pfcZLmcfl_Array;
            delete window.cdc_adoQpoasnfa76pfcZLmcfl_Promise;
            delete window.cdc_adoQpoasnfa76pfcZLmcfl_Symbol;

            // Mock plugins
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5],
            });

            // Mock languages
            Object.defineProperty(navigator, 'languages', {
                get: () => ['en-US', 'en'],
            });

            // Mock permissions
            const originalQuery = window.navigator.permissions.query;
            window.navigator.permissions.query = (parameters) => (
                parameters.name === 'notifications' ?
                    Promise.resolve({ state: Notification.permission }) :
                    originalQuery(parameters)
            );
        """)

    async def navigate_to_wechat(self) -> bool:
        """Navigate to WeChat web version"""
        try:
            logger.info(f"Navigating to WeChat: {WeChatConfig.LOGIN_URL}")

            if not self.page:
                raise RuntimeError("Browser not initialized. Call setup() first.")

            # Navigate to WeChat
            response = await self.page.goto(
                WeChatConfig.LOGIN_URL,
                wait_until="domcontentloaded"
            )

            if response and response.status == 200:
                logger.info("Successfully loaded WeChat web page")

                # Wait for QR code to appear (indicates page loaded correctly)
                try:
                    await self.page.wait_for_selector(
                        WeChatConfig.SELECTORS["qr_code"],
                        timeout=10000
                    )
                    logger.info("QR code detected - WeChat page loaded successfully")
                    return True
                except Exception as e:
                    logger.warning(f"QR code not detected: {e}")
                    return True  # Page might still be functional

            else:
                status = response.status if response else "No response"
                logger.error(f"Failed to load WeChat page. Status: {status}")
                return False

        except Exception as e:
            logger.error(f"Error navigating to WeChat: {e}")
            return False

    async def wait_for_login(self, timeout: int = 60) -> bool:
        """Wait for user to scan QR code and login"""
        try:
            logger.info("Waiting for user to scan QR code...")

            if not self.page:
                raise RuntimeError("Browser not initialized")

            # Wait for avatar to appear (indicates successful login)
            await self.page.wait_for_selector(
                WeChatConfig.SELECTORS["user_avatar"],
                timeout=timeout * 1000
            )

            logger.info("User successfully logged in to WeChat")
            return True

        except Exception as e:
            logger.warning(f"Login timeout or failed: {e}")
            return False

    async def get_page_info(self) -> Dict[str, Any]:
        """Get basic page information for verification"""
        if not self.page:
            return {}

        try:
            return {
                "url": self.page.url,
                "title": await self.page.title(),
                "is_wechat": "wx.qq.com" in self.page.url,
            }
        except Exception as e:
            logger.error(f"Error getting page info: {e}")
            return {}

    async def take_screenshot(self, filepath: Optional[Path] = None) -> Optional[Path]:
        """Take a screenshot for debugging"""
        if not self.page:
            return None

        try:
            if not filepath:
                filepath = Path("logs") / "screenshot.png"

            filepath.parent.mkdir(exist_ok=True)
            await self.page.screenshot(path=str(filepath))
            logger.info(f"Screenshot saved to {filepath}")
            return filepath

        except Exception as e:
            logger.error(f"Error taking screenshot: {e}")
            return None

    async def cleanup(self) -> None:
        """Clean up browser resources"""
        try:
            if self.page:
                await self.page.close()
                self.page = None

            if self.context:
                await self.context.close()
                self.context = None

            if self.browser:
                await self.browser.close()
                self.browser = None

            if self.playwright:
                await self.playwright.stop()
                self.playwright = None

            logger.info("Browser cleanup completed")

        except Exception as e:
            logger.error(f"Error during cleanup: {e}")

    async def __aenter__(self):
        """Async context manager entry"""
        await self.setup()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.cleanup()


# Convenience function for quick testing
async def test_wechat_access():
    """Quick test to verify WeChat access works"""
    async with BrowserManager() as browser:
        success = await browser.navigate_to_wechat()
        if success:
            info = await browser.get_page_info()
            logger.info(f"WeChat access test successful: {info}")

            # Take screenshot for verification
            await browser.take_screenshot()
            return True
        else:
            logger.error("WeChat access test failed")
            return False


if __name__ == "__main__":
    # Run basic test
    asyncio.run(test_wechat_access())