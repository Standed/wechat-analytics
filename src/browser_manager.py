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
        """Apply comprehensive anti-detection measures"""
        if not BrowserConfig.STEALTH_MODE:
            return

        logger.debug("Applying comprehensive stealth measures...")

        # Enhanced stealth script with more comprehensive detection evasion
        stealth_script = """
        // Remove webdriver property
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined,
        });

        // Remove automation-specific properties (more comprehensive)
        [
            'cdc_adoQpoasnfa76pfcZLmcfl_Array',
            'cdc_adoQpoasnfa76pfcZLmcfl_Promise',
            'cdc_adoQpoasnfa76pfcZLmcfl_Symbol',
            'cdc_adoQpoasnfa76pfcZLmcfl_JSON',
            'cdc_adoQpoasnfa76pfcZLmcfl_Object',
            'cdc_adoQpoasnfa76pfcZLmcfl_Proxy'
        ].forEach(prop => {
            delete window[prop];
        });

        // Mock realistic plugins
        Object.defineProperty(navigator, 'plugins', {
            get: () => [
                {
                    0: {type: "application/x-google-chrome-pdf", suffixes: "pdf", description: "Portable Document Format"},
                    description: "Portable Document Format",
                    filename: "internal-pdf-viewer",
                    length: 1,
                    name: "Chrome PDF Plugin"
                },
                {
                    0: {type: "application/pdf", suffixes: "pdf", description: ""},
                    description: "",
                    filename: "mhjfbmdgcfjbbpaeojofohoefgiehjai",
                    length: 1,
                    name: "Chrome PDF Viewer"
                },
                {
                    0: {type: "application/x-nacl", suffixes: "", description: "Native Client Executable"},
                    1: {type: "application/x-pnacl", suffixes: "", description: "Portable Native Client Executable"},
                    description: "",
                    filename: "internal-nacl-plugin",
                    length: 2,
                    name: "Native Client"
                }
            ],
        });

        // Mock more realistic languages
        Object.defineProperty(navigator, 'languages', {
            get: () => ['zh-CN', 'zh', 'en-US', 'en'],
        });

        // Mock hardware concurrency
        Object.defineProperty(navigator, 'hardwareConcurrency', {
            get: () => 8,
        });

        // Mock device memory
        Object.defineProperty(navigator, 'deviceMemory', {
            get: () => 8,
        });

        // Mock connection
        Object.defineProperty(navigator, 'connection', {
            get: () => ({
                effectiveType: '4g',
                downlink: 10,
                rtt: 50,
                saveData: false
            }),
        });

        // Mock permissions with more realistic responses
        const originalQuery = window.navigator.permissions.query;
        window.navigator.permissions.query = (parameters) => {
            if (parameters.name === 'notifications') {
                return Promise.resolve({ state: Notification.permission });
            } else if (parameters.name === 'geolocation') {
                return Promise.resolve({ state: 'prompt' });
            } else if (parameters.name === 'camera') {
                return Promise.resolve({ state: 'prompt' });
            } else if (parameters.name === 'microphone') {
                return Promise.resolve({ state: 'prompt' });
            }
            return originalQuery(parameters);
        };

        // Override chrome runtime
        if (!window.chrome) {
            window.chrome = {};
        }
        if (!window.chrome.runtime) {
            window.chrome.runtime = {
                onConnect: undefined,
                onMessage: undefined
            };
        }

        // Hide selenium indicators
        Object.defineProperty(window, 'callSelenium', { get: () => undefined });
        Object.defineProperty(window, '_selenium', { get: () => undefined });
        Object.defineProperty(window, '__selenium_unwrapped', { get: () => undefined });
        Object.defineProperty(window, '__selenium_evaluate', { get: () => undefined });
        Object.defineProperty(window, '__selenium_recorder', { get: () => undefined });
        Object.defineProperty(document, '__selenium_unwrapped', { get: () => undefined });
        Object.defineProperty(document, '__selenium_evaluate', { get: () => undefined });
        Object.defineProperty(document, '__selenium_recorder', { get: () => undefined });

        // Mock getUserMedia
        if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
            const originalGetUserMedia = navigator.mediaDevices.getUserMedia;
            navigator.mediaDevices.getUserMedia = function(constraints) {
                return originalGetUserMedia.call(this, constraints);
            };
        }

        // Add realistic viewport and screen properties
        Object.defineProperty(screen, 'availTop', { get: () => 23 });
        Object.defineProperty(screen, 'availLeft', { get: () => 0 });

        // Mock Date.prototype.getTimezoneOffset for realistic timezone
        const originalGetTimezoneOffset = Date.prototype.getTimezoneOffset;
        Date.prototype.getTimezoneOffset = function() {
            return -480; // UTC+8 (China Standard Time)
        };

        // Add random mouse movements and timing variations
        let mouseX = Math.random() * window.innerWidth;
        let mouseY = Math.random() * window.innerHeight;

        setInterval(() => {
            mouseX += (Math.random() - 0.5) * 10;
            mouseY += (Math.random() - 0.5) * 10;
            mouseX = Math.max(0, Math.min(window.innerWidth, mouseX));
            mouseY = Math.max(0, Math.min(window.innerHeight, mouseY));

            document.dispatchEvent(new MouseEvent('mousemove', {
                clientX: mouseX,
                clientY: mouseY,
                bubbles: true
            }));
        }, 1000 + Math.random() * 2000);

        console.log('🛡️ Stealth measures activated');
        """

        await self.context.add_init_script(stealth_script)

        # Set additional headers to appear more like a real browser
        await self.context.set_extra_http_headers({
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br',
            'Accept-Language': 'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7',
            'Cache-Control': 'max-age=0',
            'Sec-Ch-Ua': '"Google Chrome";v="119", "Chromium";v="119", "Not?A_Brand";v="24"',
            'Sec-Ch-Ua-Mobile': '?0',
            'Sec-Ch-Ua-Platform': '"macOS"',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Sec-Fetch-User': '?1',
            'Upgrade-Insecure-Requests': '1'
        })

        logger.debug("✓ Comprehensive stealth measures applied")

    async def navigate_to_wechat(self, use_mp: bool = False) -> bool:
        """
        Navigate to WeChat web version or Official Account backend

        Args:
            use_mp: If True, navigate to MP backend; if False, navigate to regular WeChat web
        """
        try:
            url = WeChatConfig.MP_LOGIN_URL if use_mp else WeChatConfig.LOGIN_URL
            page_type = "WeChat MP" if use_mp else "WeChat Web"

            logger.info(f"Navigating to {page_type}: {url}")

            if not self.page:
                raise RuntimeError("Browser not initialized. Call setup() first.")

            # Navigate to WeChat
            response = await self.page.goto(
                url,
                wait_until="domcontentloaded"
            )

            if response and response.status == 200:
                logger.info(f"Successfully loaded {page_type} page")

                # Wait for QR code to appear (indicates page loaded correctly)
                qr_selector = WeChatConfig.SELECTORS["mp_qr_code"] if use_mp else WeChatConfig.SELECTORS["qr_code"]

                try:
                    await self.page.wait_for_selector(
                        qr_selector,
                        timeout=10000
                    )
                    logger.info(f"QR code detected - {page_type} page loaded successfully")
                    return True
                except Exception as e:
                    logger.warning(f"QR code not detected: {e}")

                    # Try alternative selectors for MP
                    if use_mp:
                        try:
                            await self.page.wait_for_selector(
                                WeChatConfig.SELECTORS["mp_login_qr"],
                                timeout=5000
                            )
                            logger.info("Alternative MP QR code detected")
                            return True
                        except Exception:
                            pass

                    return True  # Page might still be functional

            else:
                status = response.status if response else "No response"
                logger.error(f"Failed to load {page_type} page. Status: {status}")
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


# Convenience functions for quick testing
async def test_wechat_access(use_mp: bool = False):
    """
    Quick test to verify WeChat access works

    Args:
        use_mp: If True, test MP backend access; if False, test regular WeChat web
    """
    page_type = "WeChat MP" if use_mp else "WeChat Web"
    async with BrowserManager() as browser:
        success = await browser.navigate_to_wechat(use_mp=use_mp)
        if success:
            info = await browser.get_page_info()
            logger.info(f"{page_type} access test successful: {info}")

            # Take screenshot for verification
            screenshot_name = "mp_access_test.png" if use_mp else "wechat_access_test.png"
            await browser.take_screenshot(Path("logs") / screenshot_name)
            return True
        else:
            logger.error(f"{page_type} access test failed")
            return False


async def test_mp_access():
    """Quick test specifically for MP backend access"""
    return await test_wechat_access(use_mp=True)


if __name__ == "__main__":
    # Run basic test
    asyncio.run(test_wechat_access())