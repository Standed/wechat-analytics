"""
WeChat Official Account data scraper
Handles login, navigation, and article data extraction from mp.weixin.qq.com
"""
import asyncio
import json
from typing import Dict, List, Optional, Any
from pathlib import Path
from datetime import datetime, timedelta
import re

from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError
from loguru import logger

from src.browser_manager import BrowserManager
from src.utils import save_data_to_json, get_timestamp, retry_async, load_data_from_json
from src.data_extractor import DataExtractor
from src.local_storage import LocalStorage
from config.settings import WeChatConfig, DataConfig


class WeChatMPScraper:
    """WeChat Official Account data scraper"""

    def __init__(self):
        self.browser_manager = BrowserManager()
        self.is_logged_in = False
        self.account_info: Optional[Dict] = None
        self.login_timestamp: Optional[datetime] = None
        self.session_data: Optional[Dict] = None

        # Enhanced data processing components
        self.data_extractor: Optional[DataExtractor] = None
        self.local_storage = LocalStorage()

    async def setup(self) -> None:
        """Initialize browser and prepare for scraping"""
        logger.info("Setting up WeChat MP scraper")
        await self.browser_manager.setup()

        # Initialize data extractor with browser page
        if self.browser_manager.page:
            self.data_extractor = DataExtractor(self.browser_manager.page)

    async def cleanup(self) -> None:
        """Clean up resources"""
        logger.info("Cleaning up WeChat MP scraper")
        await self.browser_manager.cleanup()

    async def login(self, timeout: int = 120, try_session_restore: bool = True) -> bool:
        """
        Login to WeChat Official Account backend via QR code

        Args:
            timeout: Login timeout in seconds
            try_session_restore: Whether to try restoring previous session first

        Returns:
            bool: True if login successful
        """
        try:
            logger.info("Starting WeChat Official Account login process")

            if not self.browser_manager.page:
                raise RuntimeError("Browser not initialized. Call setup() first.")

            page = self.browser_manager.page

            # Try to restore previous session first
            if try_session_restore:
                logger.info("Attempting to restore previous session...")
                if await self._restore_session_state():
                    logger.info("✓ Login restored from previous session")
                    return True
                else:
                    logger.info("Session restoration failed, proceeding with fresh login")

            # Navigate to MP login page
            logger.info(f"Navigating to {WeChatConfig.MP_LOGIN_URL}")
            await page.goto(WeChatConfig.MP_LOGIN_URL, wait_until="domcontentloaded")

            # Wait for QR code to appear - enhanced with multiple detection strategies
            qr_detected = await self._detect_qr_code_with_fallbacks(page)
            if not qr_detected:
                logger.error("No QR code found after trying all detection methods")
                return False

            # Take screenshot for debugging
            await self.browser_manager.take_screenshot(
                Path("logs") / f"mp_login_qr_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            )

            # Wait for successful login
            logger.info(f"Waiting for login completion (timeout: {timeout}s)")
            try:
                # Wait for either user info or nickname to appear indicating successful login
                await page.wait_for_selector(
                    f"{WeChatConfig.SELECTORS['mp_user_info']}, {WeChatConfig.SELECTORS['mp_nickname']}",
                    timeout=timeout * 1000
                )

                logger.info("Login successful - user interface detected")
                self.is_logged_in = True
                self.login_timestamp = datetime.now()

                # Extract basic account info
                await self._extract_account_info()

                # Save session for persistence
                await self._save_session_state()

                return True

            except PlaywrightTimeoutError:
                logger.warning(f"Login timeout after {timeout} seconds")
                return False

        except Exception as e:
            logger.error(f"Login process failed: {e}")
            return False

    async def _detect_qr_code_with_fallbacks(self, page: Page) -> bool:
        """
        Enhanced QR code detection with multiple fallback strategies

        Returns:
            bool: True if QR code was detected
        """
        # Primary QR code selectors to try
        qr_selectors = [
            WeChatConfig.SELECTORS["mp_qr_code"],  # Main selector
            WeChatConfig.SELECTORS["mp_login_qr"],  # Alternative selector
            ".qrcode",  # Generic QR code class
            "#qrcode",  # QR code ID
            "[class*='qr']",  # Any class containing 'qr'
            "[id*='qr']",  # Any ID containing 'qr'
            "img[src*='qr']",  # QR code images
            "canvas",  # QR code might be in canvas
            ".login_qrcode",  # WeChat specific
            ".wxqrcode",  # WeChat specific
            ".wx-qrcode"  # WeChat specific
        ]

        logger.info("Attempting to detect QR code with multiple strategies...")

        # Strategy 1: Try each selector with short timeout
        for i, selector in enumerate(qr_selectors, 1):
            try:
                logger.debug(f"Trying QR selector {i}/{len(qr_selectors)}: {selector}")
                await page.wait_for_selector(selector, timeout=2000)
                logger.info(f"✓ QR code detected using selector: {selector}")

                # Take screenshot of detected QR code for verification
                try:
                    qr_element = await page.query_selector(selector)
                    if qr_element:
                        await qr_element.screenshot(
                            path=str(Path("logs") / f"detected_qr_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
                        )
                        logger.debug("QR code screenshot saved for verification")
                except:
                    pass

                return True
            except PlaywrightTimeoutError:
                continue

        # Strategy 2: Look for images that might be QR codes
        logger.debug("Trying image-based QR detection...")
        try:
            images = await page.query_selector_all("img")
            for img in images:
                try:
                    src = await img.get_attribute("src")
                    alt = await img.get_attribute("alt")
                    title = await img.get_attribute("title")

                    # Check if image attributes suggest it's a QR code
                    text_to_check = " ".join(filter(None, [src or "", alt or "", title or ""])).lower()
                    qr_keywords = ["qr", "二维码", "qrcode", "login", "scan"]

                    if any(keyword in text_to_check for keyword in qr_keywords):
                        logger.info(f"✓ Potential QR code image found: {src}")
                        return True
                except:
                    continue
        except:
            pass

        # Strategy 3: Check page content for QR-related text
        logger.debug("Checking page content for QR-related indicators...")
        try:
            page_content = await page.content()
            qr_indicators = [
                "扫码登录", "扫描二维码", "微信扫码", "scan qr", "qr code",
                "请使用微信扫描", "用微信扫描二维码"
            ]

            content_lower = page_content.lower()
            for indicator in qr_indicators:
                if indicator in content_lower:
                    logger.info(f"✓ QR-related content found: '{indicator}'")
                    # Page likely has QR code even if we can't find the element
                    return True
        except:
            pass

        # Strategy 4: Wait a bit longer with relaxed selector
        logger.debug("Final attempt with relaxed detection...")
        try:
            # Wait for any element that might contain QR code
            await page.wait_for_function(
                """() => {
                    // Look for elements with QR-related classes, IDs, or text
                    const elements = document.querySelectorAll('*');
                    for (let el of elements) {
                        const text = (el.className + ' ' + el.id + ' ' + el.textContent).toLowerCase();
                        if (text.includes('qr') || text.includes('二维码') || text.includes('扫码')) {
                            return true;
                        }
                    }
                    return false;
                }""",
                timeout=5000
            )
            logger.info("✓ QR code indicators found via content analysis")
            return True
        except:
            pass

        logger.warning("No QR code detected after trying all strategies")
        return False

    async def _save_session_state(self) -> None:
        """Save current session state for persistence"""
        try:
            if not self.browser_manager.page:
                return

            # Get current cookies and local storage
            cookies = await self.browser_manager.page.context.cookies()

            # Get local storage data
            local_storage = await self.browser_manager.page.evaluate("""() => {
                const storage = {};
                for (let i = 0; i < localStorage.length; i++) {
                    const key = localStorage.key(i);
                    storage[key] = localStorage.getItem(key);
                }
                return storage;
            }""")

            # Get session storage data
            session_storage = await self.browser_manager.page.evaluate("""() => {
                const storage = {};
                for (let i = 0; i < sessionStorage.length; i++) {
                    const key = sessionStorage.key(i);
                    storage[key] = sessionStorage.getItem(key);
                }
                return storage;
            }""")

            self.session_data = {
                "cookies": cookies,
                "local_storage": local_storage,
                "session_storage": session_storage,
                "url": self.browser_manager.page.url,
                "login_timestamp": self.login_timestamp.isoformat() if self.login_timestamp else None,
                "account_info": self.account_info
            }

            # Save to file for persistence across runs
            session_file = DataConfig.DATA_DIR / "wechat_session.json"
            save_data_to_json(self.session_data, session_file)
            logger.info("Session state saved for persistence")

        except Exception as e:
            logger.warning(f"Failed to save session state: {e}")

    async def _restore_session_state(self) -> bool:
        """
        Attempt to restore previous session state

        Returns:
            bool: True if session was successfully restored
        """
        try:
            session_file = DataConfig.DATA_DIR / "wechat_session.json"
            if not session_file.exists():
                logger.debug("No previous session found")
                return False

            # Load session data
            session_data = load_data_from_json(session_file)
            if not session_data:
                logger.debug("Failed to load session data")
                return False

            # Check if session is still valid (e.g., not too old)
            if session_data.get("login_timestamp"):
                login_time = datetime.fromisoformat(session_data["login_timestamp"])
                time_diff = datetime.now() - login_time

                # Sessions older than 24 hours are considered expired
                if time_diff > timedelta(hours=24):
                    logger.info("Previous session expired (>24h old)")
                    return False

            page = self.browser_manager.page
            if not page:
                return False

            # Restore cookies
            if session_data.get("cookies"):
                await page.context.add_cookies(session_data["cookies"])
                logger.debug("Cookies restored")

            # Navigate to saved URL
            if session_data.get("url"):
                await page.goto(session_data["url"], wait_until="domcontentloaded")
                await asyncio.sleep(2)  # Wait for page to settle

            # Restore local storage
            if session_data.get("local_storage"):
                await page.evaluate("""(storage) => {
                    for (const [key, value] of Object.entries(storage)) {
                        localStorage.setItem(key, value);
                    }
                }""", session_data["local_storage"])

            # Restore session storage
            if session_data.get("session_storage"):
                await page.evaluate("""(storage) => {
                    for (const [key, value] of Object.entries(storage)) {
                        sessionStorage.setItem(key, value);
                    }
                }""", session_data["session_storage"])

            # Verify if we're still logged in
            is_still_logged_in = await self._verify_login_status()

            if is_still_logged_in:
                self.is_logged_in = True
                self.account_info = session_data.get("account_info")
                self.login_timestamp = datetime.fromisoformat(session_data["login_timestamp"]) if session_data.get("login_timestamp") else None
                self.session_data = session_data

                logger.info("✓ Previous session successfully restored")
                return True
            else:
                logger.info("Previous session no longer valid")
                return False

        except Exception as e:
            logger.warning(f"Failed to restore session: {e}")
            return False

    async def _verify_login_status(self) -> bool:
        """
        Verify if we're currently logged in to WeChat MP

        Returns:
            bool: True if logged in
        """
        try:
            page = self.browser_manager.page
            if not page:
                return False

            # Check for login indicators
            login_indicators = [
                WeChatConfig.SELECTORS["mp_user_info"],
                WeChatConfig.SELECTORS["mp_nickname"],
                ".account_setting",
                ".nickname",
                ".user_info",
                "[class*='account']",
                "[class*='user']"
            ]

            for selector in login_indicators:
                try:
                    element = await page.wait_for_selector(selector, timeout=3000)
                    if element:
                        # Additional verification - check if element has meaningful content
                        text = await element.text_content()
                        if text and text.strip() and len(text.strip()) > 1:
                            logger.debug(f"Login verified using selector: {selector}")
                            return True
                except:
                    continue

            # Check URL patterns that indicate logged-in state
            current_url = page.url
            logged_in_patterns = [
                "mp.weixin.qq.com/cgi-bin",
                "mp.weixin.qq.com/misc",
                "token=",  # WeChat MP URLs usually have token parameter when logged in
            ]

            if any(pattern in current_url for pattern in logged_in_patterns):
                logger.debug("Login verified via URL pattern")
                return True

            return False

        except Exception as e:
            logger.debug(f"Login verification failed: {e}")
            return False

    async def _detect_articles_with_fallbacks(self, page: Page) -> List:
        """
        Enhanced article detection with comprehensive fallback strategies

        Returns:
            List of article elements found
        """
        logger.info("🔍 Detecting articles with comprehensive fallback strategies...")

        # Strategy 1: Try known article list containers
        article_list_selectors = [
            WeChatConfig.SELECTORS["mp_article_list"],
            ".appmsg_list",
            ".msg_card_list",
            ".article_list",
            ".msglist",
            ".content_list",
            "[data-id*='appmsg']",
            ".js_list",
            "#js_list",
            ".weui-panel",
            "[class*='list']"
        ]

        article_items = []
        for i, list_selector in enumerate(article_list_selectors, 1):
            try:
                logger.debug(f"Trying article list selector {i}/{len(article_list_selectors)}: {list_selector}")
                await page.wait_for_selector(list_selector, timeout=3000)

                # Find individual article items within this container
                item_selectors = [
                    f"{list_selector} .appmsg_item",
                    f"{list_selector} .msg_card",
                    f"{list_selector} .article_item",
                    f"{list_selector} [data-id]",
                    f"{list_selector} .msglist_item",
                    f"{list_selector} .content_item",
                    f"{list_selector} li",
                    f"{list_selector} .item",
                    f"{list_selector} [class*='item']"
                ]

                for item_selector in item_selectors:
                    items = await page.query_selector_all(item_selector)
                    if items and len(items) > 0:
                        article_items = items
                        logger.info(f"✓ Found {len(article_items)} articles using: {item_selector}")
                        return article_items

            except PlaywrightTimeoutError:
                continue

        # Strategy 2: Direct article item detection (no container)
        logger.debug("Trying direct article item detection...")
        direct_selectors = [
            ".appmsg_item",
            ".msg_card",
            ".article_item",
            "[data-id*='appmsg']",
            "[data-id*='msg']",
            ".msglist_item",
            ".content_item",
            "[class*='appmsg']",
            "[class*='article']",
            "[data-msgid]",
            "[data-itemid]"
        ]

        for selector in direct_selectors:
            try:
                items = await page.query_selector_all(selector)
                if items and len(items) > 0:
                    logger.info(f"✓ Found {len(items)} articles using direct selector: {selector}")
                    return items
            except:
                continue

        # Strategy 3: Look for elements with title attributes or article-like text
        logger.debug("Trying semantic article detection...")
        try:
            # Look for elements that contain article titles
            potential_articles = await page.evaluate("""() => {
                const elements = [];
                const allElements = document.querySelectorAll('*');

                for (let el of allElements) {
                    const text = el.textContent || '';
                    const title = el.title || '';
                    const className = el.className || '';

                    // Look for elements that seem like articles
                    const hasArticleIndicators = (
                        text.length > 10 && text.length < 200 &&
                        (className.includes('title') ||
                         className.includes('item') ||
                         className.includes('card') ||
                         title.length > 5 ||
                         el.tagName === 'H1' ||
                         el.tagName === 'H2' ||
                         el.tagName === 'H3')
                    );

                    if (hasArticleIndicators) {
                        elements.push({
                            element: el,
                            text: text.substring(0, 100),
                            className: className
                        });
                    }
                }

                return elements.slice(0, 20); // Limit to first 20 candidates
            }""")

            if potential_articles and len(potential_articles) > 0:
                logger.info(f"✓ Found {len(potential_articles)} potential articles via semantic detection")
                # Convert back to elements (this is a simplified approach)
                semantic_items = await page.query_selector_all('[class*="title"], [class*="item"], [class*="card"], h1, h2, h3')
                if semantic_items:
                    return semantic_items[:10]  # Limit to avoid too many false positives

        except Exception as e:
            logger.debug(f"Semantic detection failed: {e}")

        # Strategy 4: Try table-based layout detection
        logger.debug("Trying table-based article detection...")
        try:
            table_selectors = [
                "table tr",
                ".table tr",
                "[role='row']",
                ".row",
                "[class*='row']"
            ]

            for selector in table_selectors:
                rows = await page.query_selector_all(selector)
                if rows and len(rows) > 2:  # Need at least a few rows to be meaningful
                    # Filter rows that might contain article data
                    meaningful_rows = []
                    for row in rows[:10]:  # Check first 10 rows
                        try:
                            text = await row.text_content()
                            if text and len(text.strip()) > 10:
                                meaningful_rows.append(row)
                        except:
                            continue

                    if meaningful_rows:
                        logger.info(f"✓ Found {len(meaningful_rows)} articles in table layout: {selector}")
                        return meaningful_rows

        except Exception as e:
            logger.debug(f"Table detection failed: {e}")

        # Strategy 5: Wait and retry with relaxed criteria
        logger.debug("Waiting and retrying with relaxed criteria...")
        try:
            await asyncio.sleep(3)  # Give page more time to load

            # Very broad search
            broad_selectors = [
                "[class*='msg']",
                "[class*='article']",
                "[class*='content']",
                "[class*='item']",
                "[id*='msg']",
                "[id*='article']",
                "li",
                "div[data-id]",
                "[data-*]"
            ]

            for selector in broad_selectors:
                try:
                    elements = await page.query_selector_all(selector)
                    # Filter elements that have meaningful content
                    filtered_elements = []
                    for element in elements[:20]:  # Check first 20
                        try:
                            text = await element.text_content()
                            if text and len(text.strip()) > 5 and len(text.strip()) < 500:
                                filtered_elements.append(element)
                        except:
                            continue

                    if len(filtered_elements) >= 3:  # Need at least 3 to be meaningful
                        logger.info(f"✓ Found {len(filtered_elements)} articles with broad search: {selector}")
                        return filtered_elements

                except:
                    continue

        except:
            pass

        logger.warning("❌ No articles found after trying all detection strategies")
        return []

    async def _extract_account_info(self) -> None:
        """Extract basic account information after login"""
        try:
            page = self.browser_manager.page

            # Try to extract account nickname
            try:
                nickname_element = await page.wait_for_selector(
                    WeChatConfig.SELECTORS["mp_nickname"],
                    timeout=5000
                )
                nickname = await nickname_element.text_content() if nickname_element else "Unknown"
            except PlaywrightTimeoutError:
                nickname = "Unknown"

            # Get current URL for verification
            current_url = page.url

            self.account_info = {
                "nickname": nickname.strip() if nickname else "Unknown",
                "login_time": get_timestamp(),
                "login_url": current_url,
                "is_authenticated": True
            }

            logger.info(f"Account info extracted: {self.account_info['nickname']}")

        except Exception as e:
            logger.error(f"Failed to extract account info: {e}")
            self.account_info = {
                "nickname": "Unknown",
                "login_time": get_timestamp(),
                "login_url": self.browser_manager.page.url,
                "is_authenticated": False
            }

    async def navigate_to_statistics(self) -> bool:
        """Navigate to the statistics/analytics page with retry logic"""
        return await retry_async(
            self._navigate_to_statistics_impl,
            max_retries=3,
            delay=2.0
        )

    async def _navigate_to_statistics_impl(self) -> bool:
        """Implementation of statistics navigation"""
        try:
            if not self.is_logged_in:
                logger.error("Must be logged in before navigating to statistics")
                return False

            page = self.browser_manager.page
            logger.info("Navigating to statistics page")

            # Try multiple navigation strategies
            navigation_selectors = [
                WeChatConfig.SELECTORS["mp_nav_statistics"],
                "a[href*='appmsganalysis']",
                "a[href*='statistics']",
                ".menu_item[title*='统计']",
                ".menu_item[title*='数据统计']",
                "a[href*='misc/appmsganalysis']",
                "[data-name='数据统计']",
                ".nav_item[href*='analysis']"
            ]

            navigation_success = False
            for i, selector in enumerate(navigation_selectors, 1):
                try:
                    logger.debug(f"Trying navigation selector {i}/{len(navigation_selectors)}: {selector}")

                    # Look for navigation link
                    nav_element = await page.wait_for_selector(selector, timeout=5000)
                    if nav_element:
                        # Scroll element into view if needed
                        await nav_element.scroll_into_view_if_needed()
                        await asyncio.sleep(0.5)

                        await nav_element.click()
                        logger.info(f"✓ Clicked navigation element: {selector}")

                        # Wait for page to load
                        await page.wait_for_load_state("domcontentloaded")
                        await asyncio.sleep(3)  # Give more time for dynamic content

                        # Verify we're on statistics page
                        current_url = page.url
                        if "appmsganalysis" in current_url or "statistics" in current_url:
                            logger.info("✓ Successfully navigated to statistics page")
                            navigation_success = True
                            break

                except PlaywrightTimeoutError:
                    logger.debug(f"Navigation selector not found: {selector}")
                    continue
                except Exception as e:
                    logger.debug(f"Navigation attempt failed with {selector}: {e}")
                    continue

            if not navigation_success:
                # Try direct URL navigation as fallback
                logger.info("Trying direct URL navigation to statistics")
                today = datetime.now()
                one_month_ago = today - timedelta(days=30)

                stats_url = (
                    f"{WeChatConfig.MP_LOGIN_URL}cgi-bin/appmsganalysis"
                    f"?action=show&begin_date={one_month_ago.strftime('%Y-%m-%d')}"
                    f"&end_date={today.strftime('%Y-%m-%d')}"
                )

                await page.goto(stats_url, wait_until="domcontentloaded")
                await asyncio.sleep(3)

                # Verify URL changed
                if "appmsganalysis" in page.url:
                    logger.info("✓ Direct URL navigation successful")
                    navigation_success = True

            # Take screenshot for verification
            await self.browser_manager.take_screenshot(
                Path("logs") / f"mp_statistics_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            )

            if not navigation_success:
                raise RuntimeError("All navigation strategies failed")

            return True

        except Exception as e:
            logger.error(f"Failed to navigate to statistics: {e}")
            raise

    async def extract_article_data(self, date_range_days: int = 30) -> List[Dict[str, Any]]:
        """
        Extract article performance data with comprehensive error handling

        Args:
            date_range_days: Number of days to look back for articles

        Returns:
            List of article data dictionaries
        """
        return await retry_async(
            self._extract_article_data_impl,
            max_retries=2,
            delay=3.0,
            date_range_days=date_range_days
        )

    async def _extract_article_data_impl(self, date_range_days: int = 30) -> List[Dict[str, Any]]:
        """Implementation of article data extraction"""
        try:
            logger.info(f"🔍 Extracting article data for last {date_range_days} days")

            if not self.is_logged_in:
                raise RuntimeError("Must be logged in to extract article data")

            page = self.browser_manager.page
            if not page:
                raise RuntimeError("Browser page not available")

            articles = []

            # Try to navigate to content management first
            try:
                logger.debug("Attempting to navigate to content management...")
                content_mgmt_selectors = [
                    WeChatConfig.SELECTORS["mp_content_management"],
                    "a[href*='appmsg']",
                    "a[href*='素材管理']",
                    ".menu_item[href*='appmsg']",
                    "[data-name='素材管理']"
                ]

                for selector in content_mgmt_selectors:
                    try:
                        element = await page.wait_for_selector(selector, timeout=5000)
                        if element:
                            await element.click()
                            await page.wait_for_load_state("domcontentloaded")
                            await asyncio.sleep(3)
                            logger.debug(f"✓ Navigated using: {selector}")
                            break
                    except PlaywrightTimeoutError:
                        continue

            except Exception as e:
                logger.warning(f"Could not navigate to content management: {e}")

            # Enhanced article detection with comprehensive fallback strategies
            logger.info("🔍 Detecting articles...")
            article_items = await self._detect_articles_with_fallbacks(page)

            if not article_items:
                logger.warning("No article items found - taking debug screenshot")
                # Take screenshot for debugging
                await self.browser_manager.take_screenshot(
                    Path("logs") / f"no_articles_found_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                )

                # Save page HTML for debugging
                try:
                    page_content = await page.content()
                    debug_file = Path("logs") / f"page_content_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
                    debug_file.write_text(page_content, encoding='utf-8')
                    logger.debug(f"Page content saved to {debug_file}")
                except Exception as e:
                    logger.debug(f"Failed to save page content: {e}")

                raise RuntimeError("No articles found on the page")

            logger.info(f"✓ Found {len(article_items)} article elements")

            # Extract data from each article with individual error handling
            successful_extractions = 0
            failed_extractions = 0

            for idx, item in enumerate(article_items[:20]):  # Limit to first 20 for testing
                try:
                    logger.debug(f"Extracting article {idx + 1}/{min(len(article_items), 20)}")
                    article_data = await self._extract_single_article_data(item, idx)

                    if article_data and article_data.get('title') != 'Unknown Title':
                        articles.append(article_data)
                        successful_extractions += 1
                        logger.debug(f"✓ Successfully extracted: {article_data['title'][:50]}...")
                    else:
                        failed_extractions += 1
                        logger.debug(f"⚠ No meaningful data extracted for article {idx}")

                except Exception as e:
                    failed_extractions += 1
                    logger.warning(f"❌ Failed to extract data for article {idx}: {e}")
                    continue

            logger.info(f"✅ Article extraction completed: {successful_extractions} successful, {failed_extractions} failed")

            if not articles:
                raise RuntimeError("No meaningful article data was extracted")

            # Save extracted data with enhanced metadata
            try:
                data_file = DataConfig.DATA_DIR / f"articles_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                extraction_summary = {
                    "extraction_time": get_timestamp(),
                    "account_info": self.account_info,
                    "date_range_days": date_range_days,
                    "total_articles_found": len(article_items),
                    "articles_extracted": len(articles),
                    "successful_extractions": successful_extractions,
                    "failed_extractions": failed_extractions,
                    "extraction_success_rate": f"{(successful_extractions / (successful_extractions + failed_extractions) * 100):.1f}%" if (successful_extractions + failed_extractions) > 0 else "0%",
                    "articles": articles
                }

                save_data_to_json(extraction_summary, data_file)
                logger.info(f"✅ Article data saved to {data_file}")

            except Exception as e:
                logger.error(f"Failed to save article data: {e}")
                # Don't fail the whole operation if saving fails
                pass

            return articles

        except Exception as e:
            logger.error(f"❌ Article data extraction failed: {e}")

            # Take debug screenshot on failure
            try:
                await self.browser_manager.take_screenshot(
                    Path("logs") / f"extraction_failed_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                )
            except:
                pass

            raise

    async def _extract_single_article_data(self, item_element, index: int) -> Optional[Dict[str, Any]]:
        """Extract data from a single article item with enhanced detection"""
        try:
            # Enhanced title extraction with multiple strategies
            title = await self._extract_article_title(item_element)

            # Enhanced date extraction
            publish_date = await self._extract_article_date(item_element)

            # Extract metrics (reading count, likes, etc.)
            metrics = await self._extract_article_metrics(item_element)

            # Extract additional metadata
            metadata = await self._extract_article_metadata(item_element)

            article_data = {
                "index": index,
                "title": title,
                "publish_date": publish_date,
                "extraction_time": get_timestamp(),
                **metrics,
                **metadata
            }

            logger.debug(f"✓ Extracted article: {title[:50]}...")
            return article_data

        except Exception as e:
            logger.warning(f"Failed to extract article data at index {index}: {e}")
            return None

    async def _extract_article_title(self, item_element) -> str:
        """Enhanced title extraction with comprehensive fallbacks"""
        # Primary title selectors
        title_selectors = [
            ".appmsg_title",
            ".msg_title",
            ".article_title",
            ".title",
            ".msglist_title",
            ".content_title",
            "h1", "h2", "h3", "h4", "h5",
            "[class*='title']",
            "[data-title]",
            "a[title]",
            ".subject",
            ".headline"
        ]

        for selector in title_selectors:
            try:
                title_elem = await item_element.query_selector(selector)
                if title_elem:
                    title_text = await title_elem.text_content()
                    if title_text and title_text.strip() and len(title_text.strip()) > 2:
                        return title_text.strip()
            except:
                continue

        # Fallback: try to get title from attributes
        try:
            title_attr = await item_element.get_attribute("title")
            if title_attr and title_attr.strip():
                return title_attr.strip()
        except:
            pass

        # Fallback: look for link text that might be the title
        try:
            links = await item_element.query_selector_all("a")
            for link in links:
                try:
                    link_text = await link.text_content()
                    if link_text and len(link_text.strip()) > 5 and len(link_text.strip()) < 200:
                        return link_text.strip()
                except:
                    continue
        except:
            pass

        # Last resort: get first meaningful text from the element
        try:
            all_text = await item_element.text_content()
            if all_text:
                # Take first line that's not too short or too long
                lines = all_text.split('\n')
                for line in lines:
                    line = line.strip()
                    if 5 < len(line) < 200:
                        return line
        except:
            pass

        return "Unknown Title"

    async def _extract_article_date(self, item_element) -> str:
        """Enhanced date extraction with multiple patterns"""
        date_selectors = [
            ".appmsg_date",
            ".msg_date",
            ".publish_time",
            ".create_time",
            ".date",
            ".time",
            "[class*='date']",
            "[class*='time']",
            "[data-date]",
            "[data-time]",
            ".timestamp",
            ".pubtime"
        ]

        for selector in date_selectors:
            try:
                date_elem = await item_element.query_selector(selector)
                if date_elem:
                    date_text = await date_elem.text_content()
                    if date_text and date_text.strip():
                        return date_text.strip()
            except:
                continue

        # Look for date patterns in text content
        try:
            all_text = await item_element.text_content()
            if all_text:
                import re
                # Look for common date patterns
                date_patterns = [
                    r'\d{4}-\d{2}-\d{2}',  # 2024-09-20
                    r'\d{4}/\d{2}/\d{2}',  # 2024/09/20
                    r'\d{2}-\d{2}',        # 09-20
                    r'\d+天前',             # 3天前
                    r'\d+小时前',           # 5小时前
                    r'\d+分钟前',           # 30分钟前
                    r'昨天',                # 昨天
                    r'今天',                # 今天
                ]

                for pattern in date_patterns:
                    match = re.search(pattern, all_text)
                    if match:
                        return match.group()
        except:
            pass

        return "Unknown Date"

    async def _extract_article_metadata(self, item_element) -> Dict[str, Any]:
        """Extract additional metadata from article element"""
        metadata = {}

        try:
            # Try to extract article ID
            id_attributes = ['data-id', 'data-msgid', 'data-itemid', 'id']
            for attr in id_attributes:
                try:
                    value = await item_element.get_attribute(attr)
                    if value:
                        metadata['article_id'] = value
                        break
                except:
                    continue

            # Try to extract article URL
            try:
                link = await item_element.query_selector("a")
                if link:
                    href = await link.get_attribute("href")
                    if href:
                        metadata['article_url'] = href
            except:
                pass

            # Try to extract author
            author_selectors = [".author", ".writer", "[class*='author']", "[data-author]"]
            for selector in author_selectors:
                try:
                    author_elem = await item_element.query_selector(selector)
                    if author_elem:
                        author_text = await author_elem.text_content()
                        if author_text and author_text.strip():
                            metadata['author'] = author_text.strip()
                            break
                except:
                    continue

            # Try to extract category/tag
            tag_selectors = [".tag", ".category", "[class*='tag']", "[class*='category']"]
            for selector in tag_selectors:
                try:
                    tag_elem = await item_element.query_selector(selector)
                    if tag_elem:
                        tag_text = await tag_elem.text_content()
                        if tag_text and tag_text.strip():
                            metadata['category'] = tag_text.strip()
                            break
                except:
                    continue

        except Exception as e:
            logger.debug(f"Failed to extract metadata: {e}")

        return metadata

    async def _extract_article_metrics(self, item_element) -> Dict[str, Any]:
        """Extract metrics (views, likes, shares) from an article item"""
        metrics = {
            "read_count": 0,
            "like_count": 0,
            "share_count": 0,
            "comment_count": 0
        }

        # Metric selectors mapping
        metric_selectors = {
            "read_count": [".appmsg_read_count", ".read_num", "[data-read]"],
            "like_count": [".appmsg_like_count", ".like_num", "[data-like]"],
            "share_count": [".appmsg_share_count", ".share_num", "[data-share]"],
            "comment_count": [".comment_count", ".comment_num", "[data-comment]"]
        }

        for metric_name, selectors in metric_selectors.items():
            for selector in selectors:
                try:
                    elem = await item_element.query_selector(selector)
                    if elem:
                        text = await elem.text_content()
                        if text:
                            # Extract numbers from text
                            numbers = re.findall(r'\d+', text.strip())
                            if numbers:
                                metrics[metric_name] = int(numbers[0])
                                break
                except:
                    continue

        return metrics

    async def extract_enhanced_data(self, date_range_days: int = 30, save_to_db: bool = True) -> Dict[str, Any]:
        """
        Enhanced article data extraction with comprehensive metrics and local storage

        Args:
            date_range_days: Number of days to look back for articles
            save_to_db: Whether to save data to local SQLite database

        Returns:
            Dictionary containing enhanced extraction results
        """
        results = {
            "success": False,
            "articles_extracted": 0,
            "articles": [],
            "database_saved": False,
            "export_files": [],
            "errors": []
        }

        try:
            logger.info(f"🚀 Starting enhanced data extraction for last {date_range_days} days")

            if not self.is_logged_in:
                raise RuntimeError("Must be logged in to extract article data")

            if not self.data_extractor:
                raise RuntimeError("Data extractor not initialized. Call setup() first.")

            page = self.browser_manager.page
            if not page:
                raise RuntimeError("Browser page not available")

            # Navigate to content management if needed
            try:
                await self._navigate_to_content_management()
            except Exception as e:
                logger.warning(f"Could not navigate to content management: {e}")

            # Enhanced article detection
            logger.info("🔍 Detecting articles with enhanced strategies...")
            article_items = await self._detect_articles_with_fallbacks(page)

            if not article_items:
                logger.warning("No article items found")
                # Take debug screenshot
                await self.browser_manager.take_screenshot(
                    Path("logs") / f"no_articles_enhanced_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                )
                raise RuntimeError("No articles found on the page")

            logger.info(f"✓ Found {len(article_items)} article elements")

            # Extract comprehensive metrics using enhanced extractor
            logger.info("📊 Extracting comprehensive article metrics...")
            articles_data = await self.data_extractor.extract_full_metrics(article_items)

            results["articles"] = articles_data
            results["articles_extracted"] = len(articles_data)

            if not articles_data:
                raise RuntimeError("No meaningful article data was extracted")

            logger.info(f"✅ Successfully extracted {len(articles_data)} articles with full metrics")

            # Save to local database if requested
            if save_to_db:
                logger.info("💾 Saving data to local SQLite database...")
                try:
                    save_results = self.local_storage.save_to_sqlite(articles_data, self.account_info)
                    results["database_saved"] = save_results["success"]
                    results["database_stats"] = {
                        "new_articles": save_results.get("new_articles", 0),
                        "updated_articles": save_results.get("updated_articles", 0),
                        "duplicates_skipped": save_results.get("duplicates_skipped", 0)
                    }

                    if save_results["success"]:
                        logger.info(f"✅ Database save successful: {save_results['new_articles']} new, "
                                  f"{save_results['updated_articles']} updated, "
                                  f"{save_results['duplicates_skipped']} duplicates")
                    else:
                        logger.error("❌ Database save failed")
                        results["errors"].extend(save_results.get("errors", []))

                except Exception as e:
                    logger.error(f"Database save failed: {e}")
                    results["errors"].append(f"Database save error: {e}")

            # Generate export files
            logger.info("📋 Generating export files...")
            try:
                # CSV export
                csv_file = self.local_storage.export_to_csv(date_filter="last_30_days")
                results["export_files"].append(str(csv_file))

                # Excel export with multiple sheets
                excel_file = self.local_storage.export_to_excel(date_filter="last_30_days")
                results["export_files"].append(str(excel_file))

                logger.info(f"✅ Export files generated: {len(results['export_files'])} files")

            except Exception as e:
                logger.error(f"Export generation failed: {e}")
                results["errors"].append(f"Export error: {e}")

            # Get database statistics
            try:
                db_stats = self.local_storage.get_statistics()
                results["database_statistics"] = db_stats
            except Exception as e:
                logger.warning(f"Could not get database statistics: {e}")

            results["success"] = True
            logger.info("🎉 Enhanced data extraction completed successfully")

        except Exception as e:
            logger.error(f"❌ Enhanced data extraction failed: {e}")
            results["errors"].append(str(e))

            # Take debug screenshot on failure
            try:
                await self.browser_manager.take_screenshot(
                    Path("logs") / f"enhanced_extraction_failed_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                )
            except:
                pass

        return results

    async def _navigate_to_content_management(self) -> bool:
        """Navigate to content management page"""
        try:
            page = self.browser_manager.page
            logger.debug("Attempting to navigate to content management...")

            content_mgmt_selectors = [
                WeChatConfig.SELECTORS["mp_content_management"],
                "a[href*='appmsg']",
                "a[href*='素材管理']",
                ".menu_item[href*='appmsg']",
                "[data-name='素材管理']",
                ".nav_item[title*='素材管理']",
                "a[title*='素材管理']"
            ]

            for selector in content_mgmt_selectors:
                try:
                    element = await page.wait_for_selector(selector, timeout=5000)
                    if element:
                        await element.scroll_into_view_if_needed()
                        await asyncio.sleep(0.5)
                        await element.click()
                        await page.wait_for_load_state("domcontentloaded")
                        await asyncio.sleep(3)
                        logger.debug(f"✓ Navigated using: {selector}")
                        return True
                except PlaywrightTimeoutError:
                    continue

            return False

        except Exception as e:
            logger.error(f"Navigation to content management failed: {e}")
            return False

    async def run_full_extraction(self, timeout: int = 120) -> Dict[str, Any]:
        """
        Run complete extraction process: login -> navigate -> extract data

        Returns:
            Dictionary containing extraction results
        """
        results = {
            "success": False,
            "login_success": False,
            "navigation_success": False,
            "articles_extracted": 0,
            "articles": [],
            "account_info": None,
            "errors": []
        }

        try:
            logger.info("Starting full WeChat MP extraction process")

            # Setup browser
            await self.setup()

            # Login
            login_success = await self.login(timeout=timeout)
            results["login_success"] = login_success

            if not login_success:
                results["errors"].append("Login failed")
                return results

            # Navigate to statistics
            nav_success = await self.navigate_to_statistics()
            results["navigation_success"] = nav_success

            if not nav_success:
                results["errors"].append("Navigation to statistics failed")
                # Continue anyway, might still be able to extract some data

            # Extract article data
            articles = await self.extract_article_data()
            results["articles"] = articles
            results["articles_extracted"] = len(articles)
            results["account_info"] = self.account_info

            if articles:
                results["success"] = True
                logger.info(f"Full extraction completed successfully - {len(articles)} articles extracted")
            else:
                results["errors"].append("No articles extracted")

        except Exception as e:
            logger.error(f"Full extraction process failed: {e}")
            results["errors"].append(str(e))

        finally:
            await self.cleanup()

        return results

    async def __aenter__(self):
        """Async context manager entry"""
        await self.setup()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.cleanup()


# Convenience function for testing
async def test_mp_extraction():
    """Test the MP extraction functionality"""
    async with WeChatMPScraper() as scraper:
        results = await scraper.run_full_extraction(timeout=120)

        logger.info("Extraction test results:")
        logger.info(f"  Login success: {results['login_success']}")
        logger.info(f"  Navigation success: {results['navigation_success']}")
        logger.info(f"  Articles extracted: {results['articles_extracted']}")

        if results["errors"]:
            logger.warning(f"  Errors: {results['errors']}")

        return results


if __name__ == "__main__":
    # Run test
    asyncio.run(test_mp_extraction())