"""
Enhanced WeChat Official Account data extraction module
Handles comprehensive metrics extraction, data validation and cleaning
"""
import re
import asyncio
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta
from pathlib import Path
import json

from playwright.async_api import Page, ElementHandle, TimeoutError as PlaywrightTimeoutError
from loguru import logger

from src.utils import get_timestamp, retry_async


class DataExtractor:
    """
    Enhanced data extractor for WeChat Official Account metrics

    Extracts comprehensive metrics including:
    - Basic metrics: title, read count, likes, shares, comments
    - Advanced metrics: average read time, completion rate, delivery rate
    - Sharing metrics: first share count, first share rate, next-day share ratio
    - Engagement metrics: next-day shares, next-day likes
    """

    def __init__(self, page: Page):
        """
        Initialize DataExtractor with browser page

        Args:
            page: Playwright page instance
        """
        self.page = page
        self.extraction_cache = {}

    async def extract_full_metrics(self, article_elements: List[ElementHandle]) -> List[Dict[str, Any]]:
        """
        Extract comprehensive metrics from all article elements

        Args:
            article_elements: List of article element handles

        Returns:
            List of article data with full metrics
        """
        logger.info(f"Extracting full metrics from {len(article_elements)} articles")

        articles_data = []
        successful_extractions = 0
        failed_extractions = 0

        for idx, element in enumerate(article_elements):
            try:
                logger.debug(f"Processing article {idx + 1}/{len(article_elements)}")

                article_data = await self._extract_single_article_full_metrics(element, idx)

                if article_data and self._is_valid_article_data(article_data):
                    # Clean and validate data
                    cleaned_data = self.clean_data(article_data)
                    validated_data = self.validate_data(cleaned_data)

                    if validated_data:
                        articles_data.append(validated_data)
                        successful_extractions += 1
                        logger.debug(f"✓ Successfully extracted: {validated_data['title'][:50]}...")
                    else:
                        failed_extractions += 1
                        logger.warning(f"Data validation failed for article {idx}")
                else:
                    failed_extractions += 1
                    logger.warning(f"Invalid article data for article {idx}")

            except Exception as e:
                failed_extractions += 1
                logger.error(f"Failed to extract article {idx}: {e}")
                continue

        logger.info(f"Extraction completed: {successful_extractions} successful, {failed_extractions} failed")
        return articles_data

    async def _extract_single_article_full_metrics(self, element: ElementHandle, index: int) -> Dict[str, Any]:
        """
        Extract comprehensive metrics from a single article element

        Args:
            element: Article element handle
            index: Article index

        Returns:
            Dictionary with comprehensive article metrics
        """
        try:
            # Basic article information
            title = await self._extract_title_enhanced(element)
            publish_date = await self._extract_publish_date_enhanced(element)
            article_id = await self._extract_article_id(element)
            article_url = await self._extract_article_url(element)

            # Basic engagement metrics
            basic_metrics = await self._extract_basic_metrics(element)

            # Advanced performance metrics
            advanced_metrics = await self._extract_advanced_metrics(element)

            # Sharing and viral metrics
            sharing_metrics = await self._extract_sharing_metrics(element)

            # Time-based metrics
            time_metrics = await self._extract_time_metrics(element)

            # Compile all data
            article_data = {
                # Basic info
                "index": index,
                "title": title,
                "article_id": article_id,
                "article_url": article_url,
                "publish_date": publish_date,
                "extraction_time": get_timestamp(),

                # Basic metrics
                **basic_metrics,

                # Advanced metrics
                **advanced_metrics,

                # Sharing metrics
                **sharing_metrics,

                # Time-based metrics
                **time_metrics,

                # Meta information
                "data_source": "wechat_mp_backend",
                "extractor_version": "2.0.0"
            }

            return article_data

        except Exception as e:
            logger.error(f"Failed to extract full metrics for article {index}: {e}")
            return None

    async def _extract_title_enhanced(self, element: ElementHandle) -> str:
        """Enhanced title extraction with comprehensive fallbacks"""
        title_selectors = [
            # Primary WeChat selectors
            ".appmsg_title",
            ".msg_title",
            ".msglist_title",
            ".article_title",
            ".content_title",

            # Generic title selectors
            ".title",
            "h1", "h2", "h3", "h4", "h5", "h6",

            # Attribute-based selectors
            "[data-title]",
            "[title]",
            "a[title]",

            # Content-based selectors
            ".subject",
            ".headline",
            ".name",

            # Link text selectors
            "a",

            # Broad selectors with filtering
            "[class*='title']",
            "[class*='subject']",
            "[class*='headline']"
        ]

        for selector in title_selectors:
            try:
                title_elem = await element.query_selector(selector)
                if title_elem:
                    # Try text content first
                    title_text = await title_elem.text_content()
                    if title_text and title_text.strip() and len(title_text.strip()) > 2:
                        return title_text.strip()

                    # Try title attribute
                    title_attr = await title_elem.get_attribute("title")
                    if title_attr and title_attr.strip():
                        return title_attr.strip()

                    # Try data-title attribute
                    data_title = await title_elem.get_attribute("data-title")
                    if data_title and data_title.strip():
                        return data_title.strip()
            except:
                continue

        # Fallback: extract from element's own text content
        try:
            all_text = await element.text_content()
            if all_text:
                lines = [line.strip() for line in all_text.split('\n') if line.strip()]
                for line in lines[:3]:  # Check first 3 lines
                    if 5 < len(line) < 200 and not line.isdigit():
                        return line
        except:
            pass

        return "Unknown Title"

    async def _extract_publish_date_enhanced(self, element: ElementHandle) -> str:
        """Enhanced date extraction with pattern recognition"""
        date_selectors = [
            ".appmsg_date",
            ".msg_date",
            ".publish_time",
            ".create_time",
            ".update_time",
            ".date",
            ".time",
            ".timestamp",
            ".pubtime",
            "[data-date]",
            "[data-time]",
            "[class*='date']",
            "[class*='time']"
        ]

        # Try structured selectors first
        for selector in date_selectors:
            try:
                date_elem = await element.query_selector(selector)
                if date_elem:
                    date_text = await date_elem.text_content()
                    if date_text and date_text.strip():
                        return self._normalize_date(date_text.strip())
            except:
                continue

        # Pattern-based extraction from full text
        try:
            all_text = await element.text_content()
            if all_text:
                return self._extract_date_from_text(all_text)
        except:
            pass

        return "Unknown Date"

    def _normalize_date(self, date_text: str) -> str:
        """Normalize date text to standard format"""
        try:
            # Handle relative dates
            if "天前" in date_text:
                days = int(re.search(r'(\d+)天前', date_text).group(1))
                target_date = datetime.now() - timedelta(days=days)
                return target_date.strftime('%Y-%m-%d')

            if "小时前" in date_text:
                hours = int(re.search(r'(\d+)小时前', date_text).group(1))
                target_date = datetime.now() - timedelta(hours=hours)
                return target_date.strftime('%Y-%m-%d %H:%M')

            if "分钟前" in date_text:
                minutes = int(re.search(r'(\d+)分钟前', date_text).group(1))
                target_date = datetime.now() - timedelta(minutes=minutes)
                return target_date.strftime('%Y-%m-%d %H:%M')

            if "昨天" in date_text:
                yesterday = datetime.now() - timedelta(days=1)
                return yesterday.strftime('%Y-%m-%d')

            if "今天" in date_text:
                return datetime.now().strftime('%Y-%m-%d')

            # Return as-is if already in good format
            return date_text

        except:
            return date_text

    def _extract_date_from_text(self, text: str) -> str:
        """Extract date using regex patterns"""
        date_patterns = [
            r'(\d{4}-\d{2}-\d{2})',  # YYYY-MM-DD
            r'(\d{4}/\d{2}/\d{2})',  # YYYY/MM/DD
            r'(\d{4}\.\d{2}\.\d{2})',  # YYYY.MM.DD
            r'(\d{2}-\d{2})',        # MM-DD
            r'(\d+天前)',             # X天前
            r'(\d+小时前)',           # X小时前
            r'(\d+分钟前)',           # X分钟前
            r'(昨天)',                # 昨天
            r'(今天)',                # 今天
        ]

        for pattern in date_patterns:
            match = re.search(pattern, text)
            if match:
                return self._normalize_date(match.group(1))

        return "Unknown Date"

    async def _extract_article_id(self, element: ElementHandle) -> Optional[str]:
        """Extract unique article identifier"""
        id_attributes = [
            'data-id',
            'data-msgid',
            'data-itemid',
            'data-appmsgid',
            'id',
            'data-key',
            'data-index'
        ]

        for attr in id_attributes:
            try:
                value = await element.get_attribute(attr)
                if value and value.strip():
                    return value.strip()
            except:
                continue

        # Generate fallback ID from title and date
        try:
            title = await self._extract_title_enhanced(element)
            date = await self._extract_publish_date_enhanced(element)
            if title != "Unknown Title" and date != "Unknown Date":
                import hashlib
                content = f"{title}_{date}"
                return hashlib.md5(content.encode()).hexdigest()[:16]
        except:
            pass

        return None

    async def _extract_article_url(self, element: ElementHandle) -> Optional[str]:
        """Extract article URL"""
        try:
            # Look for direct links
            link = await element.query_selector("a")
            if link:
                href = await link.get_attribute("href")
                if href:
                    return href

            # Look for data attributes containing URLs
            url_attributes = ['data-url', 'data-href', 'data-link']
            for attr in url_attributes:
                url = await element.get_attribute(attr)
                if url and url.startswith(('http', '//')):
                    return url
        except:
            pass

        return None

    async def _extract_basic_metrics(self, element: ElementHandle) -> Dict[str, int]:
        """Extract basic engagement metrics"""
        metrics = {
            "read_count": 0,
            "like_count": 0,
            "share_count": 0,
            "comment_count": 0,
            "collect_count": 0  # 收藏数
        }

        # Metric selector mappings
        metric_selectors = {
            "read_count": [
                ".appmsg_read_count", ".read_num", ".read_count",
                "[data-read]", "[class*='read']", ".pv"
            ],
            "like_count": [
                ".appmsg_like_count", ".like_num", ".like_count",
                "[data-like]", "[class*='like']", ".praise"
            ],
            "share_count": [
                ".appmsg_share_count", ".share_num", ".share_count",
                "[data-share]", "[class*='share']", ".forward"
            ],
            "comment_count": [
                ".comment_count", ".comment_num", ".discuss_count",
                "[data-comment]", "[class*='comment']", ".reply"
            ],
            "collect_count": [
                ".collect_count", ".bookmark_count", ".save_count",
                "[data-collect]", "[class*='collect']", ".favorite"
            ]
        }

        for metric_name, selectors in metric_selectors.items():
            value = await self._extract_numeric_metric(element, selectors)
            metrics[metric_name] = value

        return metrics

    async def _extract_advanced_metrics(self, element: ElementHandle) -> Dict[str, Union[int, float]]:
        """Extract advanced performance metrics"""
        metrics = {
            "avg_read_time": 0.0,  # 平均阅读时长 (seconds)
            "completion_rate": 0.0,  # 完读率 (percentage)
            "delivery_rate": 0.0,  # 送达率 (percentage)
            "bounce_rate": 0.0  # 跳出率 (percentage)
        }

        # Advanced metric selectors
        advanced_selectors = {
            "avg_read_time": [
                ".avg_read_time", ".read_duration", ".stay_time",
                "[data-readtime]", "[class*='duration']"
            ],
            "completion_rate": [
                ".completion_rate", ".finish_rate", ".read_completion",
                "[data-completion]", "[class*='completion']"
            ],
            "delivery_rate": [
                ".delivery_rate", ".reach_rate", ".send_rate",
                "[data-delivery]", "[class*='delivery']"
            ],
            "bounce_rate": [
                ".bounce_rate", ".exit_rate", ".leave_rate",
                "[data-bounce]", "[class*='bounce']"
            ]
        }

        for metric_name, selectors in advanced_selectors.items():
            value = await self._extract_numeric_metric(element, selectors, is_float=True)
            metrics[metric_name] = value

        return metrics

    async def _extract_sharing_metrics(self, element: ElementHandle) -> Dict[str, Union[int, float]]:
        """Extract sharing and viral metrics"""
        metrics = {
            "first_share_count": 0,  # 首次分享数
            "first_share_rate": 0.0,  # 首次分享率
            "next_day_share_ratio": 0.0,  # 次日转载比
            "next_day_share_count": 0,  # 次日分享数
            "next_day_like_count": 0,  # 次日喜欢数
            "viral_coefficient": 0.0  # 病毒系数
        }

        sharing_selectors = {
            "first_share_count": [
                ".first_share_count", ".initial_share", ".primary_share",
                "[data-firstshare]"
            ],
            "first_share_rate": [
                ".first_share_rate", ".initial_share_rate",
                "[data-firstsharerate]"
            ],
            "next_day_share_ratio": [
                ".next_day_ratio", ".tomorrow_share_ratio", ".day2_ratio",
                "[data-nextdayratio]"
            ],
            "next_day_share_count": [
                ".next_day_share", ".tomorrow_share", ".day2_share",
                "[data-nextdayshare]"
            ],
            "next_day_like_count": [
                ".next_day_like", ".tomorrow_like", ".day2_like",
                "[data-nextdaylike]"
            ]
        }

        for metric_name, selectors in sharing_selectors.items():
            is_float = "rate" in metric_name or "ratio" in metric_name or "coefficient" in metric_name
            value = await self._extract_numeric_metric(element, selectors, is_float=is_float)
            metrics[metric_name] = value

        # Calculate viral coefficient if we have the data
        if metrics["share_count"] > 0 and metrics["read_count"] > 0:
            metrics["viral_coefficient"] = round(metrics["share_count"] / metrics["read_count"], 4)

        return metrics

    async def _extract_time_metrics(self, element: ElementHandle) -> Dict[str, Union[int, float]]:
        """Extract time-based performance metrics"""
        metrics = {
            "read_time_distribution": {},  # 阅读时长分布
            "peak_read_hour": 0,  # 阅读高峰时段
            "engagement_decay_rate": 0.0  # 参与度衰减率
        }

        # These metrics are often in nested structures or require special parsing
        try:
            # Look for time distribution data (usually in data attributes or nested elements)
            time_data_selectors = [
                "[data-timedata]",
                ".time_distribution",
                ".read_timeline",
                ".engagement_timeline"
            ]

            for selector in time_data_selectors:
                time_elem = await element.query_selector(selector)
                if time_elem:
                    time_data_text = await time_elem.text_content()
                    if time_data_text:
                        # Try to parse JSON data if present
                        try:
                            time_data = json.loads(time_data_text)
                            metrics["read_time_distribution"] = time_data
                            break
                        except:
                            pass
        except:
            pass

        return metrics

    async def _extract_numeric_metric(self, element: ElementHandle, selectors: List[str], is_float: bool = False) -> Union[int, float]:
        """Extract numeric value from element using multiple selectors"""
        for selector in selectors:
            try:
                metric_elem = await element.query_selector(selector)
                if metric_elem:
                    text = await metric_elem.text_content()
                    if text:
                        # Extract numbers from text
                        text = text.strip().replace(',', '').replace('，', '')

                        # Handle percentages
                        if '%' in text:
                            numbers = re.findall(r'[\d.]+', text)
                            if numbers:
                                return float(numbers[0]) if is_float else int(float(numbers[0]))

                        # Handle regular numbers
                        numbers = re.findall(r'[\d.]+', text)
                        if numbers:
                            return float(numbers[0]) if is_float else int(float(numbers[0]))

                        # Handle Chinese number units (万, 千)
                        if '万' in text:
                            numbers = re.findall(r'([\d.]+)万', text)
                            if numbers:
                                return int(float(numbers[0]) * 10000)

                        if '千' in text:
                            numbers = re.findall(r'([\d.]+)千', text)
                            if numbers:
                                return int(float(numbers[0]) * 1000)
            except:
                continue

        return 0.0 if is_float else 0

    def validate_data(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Validate article data for completeness and consistency

        Args:
            data: Raw article data dictionary

        Returns:
            Validated data dictionary or None if validation fails
        """
        try:
            # Required fields validation
            required_fields = ['title', 'extraction_time']
            for field in required_fields:
                if field not in data or not data[field]:
                    logger.warning(f"Missing required field: {field}")
                    return None

            # Title validation
            if data['title'] == 'Unknown Title' or len(data['title'].strip()) < 3:
                logger.warning("Invalid or missing title")
                return None

            # Numeric validation
            numeric_fields = [
                'read_count', 'like_count', 'share_count', 'comment_count',
                'avg_read_time', 'completion_rate', 'delivery_rate'
            ]

            for field in numeric_fields:
                if field in data:
                    try:
                        # Ensure numeric values are within reasonable ranges
                        value = data[field]
                        if field.endswith('_rate') and not (0 <= value <= 100):
                            data[field] = max(0, min(100, value))  # Clamp to 0-100
                        elif field.endswith('_count') and value < 0:
                            data[field] = 0  # Negative counts don't make sense
                    except (TypeError, ValueError):
                        data[field] = 0

            # Date validation
            if 'publish_date' in data:
                date_text = data['publish_date']
                if date_text == 'Unknown Date':
                    data['publish_date'] = datetime.now().strftime('%Y-%m-%d')

            # Add validation timestamp
            data['validation_time'] = get_timestamp()
            data['is_validated'] = True

            return data

        except Exception as e:
            logger.error(f"Data validation failed: {e}")
            return None

    def clean_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Clean and normalize article data

        Args:
            data: Raw article data dictionary

        Returns:
            Cleaned data dictionary
        """
        try:
            cleaned_data = data.copy()

            # Clean title
            if 'title' in cleaned_data:
                title = cleaned_data['title']
                # Remove extra whitespace and normalize
                title = ' '.join(title.split())
                # Remove special characters that might cause issues
                title = re.sub(r'[^\w\s\u4e00-\u9fff\-\.,!?()（）【】《》""'']+', '', title)
                cleaned_data['title'] = title.strip()

            # Clean numeric fields
            numeric_fields = [
                'read_count', 'like_count', 'share_count', 'comment_count', 'collect_count',
                'first_share_count', 'next_day_share_count', 'next_day_like_count'
            ]

            for field in numeric_fields:
                if field in cleaned_data:
                    try:
                        value = cleaned_data[field]
                        if isinstance(value, str):
                            # Remove non-numeric characters except decimal point
                            value = re.sub(r'[^\d.]', '', value)
                            value = int(float(value)) if value else 0
                        cleaned_data[field] = max(0, int(value))  # Ensure non-negative
                    except (TypeError, ValueError):
                        cleaned_data[field] = 0

            # Clean percentage fields
            percentage_fields = [
                'completion_rate', 'delivery_rate', 'bounce_rate',
                'first_share_rate', 'next_day_share_ratio'
            ]

            for field in percentage_fields:
                if field in cleaned_data:
                    try:
                        value = cleaned_data[field]
                        if isinstance(value, str):
                            value = re.sub(r'[^\d.]', '', value)
                            value = float(value) if value else 0.0
                        cleaned_data[field] = max(0.0, min(100.0, float(value)))
                    except (TypeError, ValueError):
                        cleaned_data[field] = 0.0

            # Clean URLs
            if 'article_url' in cleaned_data and cleaned_data['article_url']:
                url = cleaned_data['article_url']
                if not url.startswith(('http://', 'https://', '//')):
                    if url.startswith('/'):
                        url = 'https://mp.weixin.qq.com' + url
                    else:
                        url = 'https://' + url
                cleaned_data['article_url'] = url

            # Add cleaning metadata
            cleaned_data['cleaning_time'] = get_timestamp()
            cleaned_data['is_cleaned'] = True

            return cleaned_data

        except Exception as e:
            logger.error(f"Data cleaning failed: {e}")
            return data  # Return original data if cleaning fails

    def _is_valid_article_data(self, data: Dict[str, Any]) -> bool:
        """Check if article data meets minimum validity requirements"""
        if not data:
            return False

        # Must have a meaningful title
        title = data.get('title', '')
        if not title or title == 'Unknown Title' or len(title.strip()) < 3:
            return False

        # Must have extraction time
        if not data.get('extraction_time'):
            return False

        # Should have at least some numeric data
        numeric_fields = ['read_count', 'like_count', 'share_count']
        has_metrics = any(data.get(field, 0) > 0 for field in numeric_fields)

        return has_metrics or data.get('publish_date', 'Unknown Date') != 'Unknown Date'