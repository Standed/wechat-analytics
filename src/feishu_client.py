"""
Feishu (Lark) API client for multi-dimensional table operations
Handles authentication, table creation, schema setup, and data synchronization
"""
import os
import time
import json
import hashlib
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta
from pathlib import Path
import requests
from loguru import logger

from config.settings import DataConfig
from src.utils import get_timestamp


class FeishuClient:
    """
    Feishu (Lark) API client for managing multi-dimensional tables

    Features:
    - OpenAPI authentication with tenant access token
    - Multi-dimensional table creation and management
    - Batch data operations with optimized performance
    - Automatic retry mechanism for failed requests
    - Data type conversion and formatting
    """

    # Feishu API endpoints
    BASE_URL = "https://open.feishu.cn/open-apis"
    AUTH_URL = f"{BASE_URL}/auth/v3/tenant_access_token/internal"
    BITABLE_URL = f"{BASE_URL}/bitable/v1"

    # Field type mappings
    FIELD_TYPES = {
        "text": 1,         # Text
        "number": 2,       # Number
        "select": 3,       # Single select
        "multi_select": 4, # Multi select
        "date": 5,         # Date
        "checkbox": 7,     # Checkbox
        "person": 11,      # Person
        "link": 15,        # Link
        "attachment": 17,  # Attachment
        "formula": 20,     # Formula
        "currency": 22,    # Currency
        "percent": 23,     # Percentage
    }

    def __init__(self, app_id: Optional[str] = None, app_secret: Optional[str] = None):
        """
        Initialize Feishu client

        Args:
            app_id: Feishu app ID
            app_secret: Feishu app secret
        """
        self.app_id = app_id or os.getenv("FEISHU_APP_ID")
        self.app_secret = app_secret or os.getenv("FEISHU_APP_SECRET")
        self.folder_token = os.getenv("FEISHU_FOLDER_TOKEN")
        self.table_prefix = os.getenv("FEISHU_TABLE_PREFIX", "WeChat Analytics")

        self.access_token = None
        self.token_expires_at = 0
        self.current_table_id = None
        self.current_app_token = None

        # Cache for table metadata
        self.table_cache = {}
        self.field_mappings = {}

        if not self.app_id or not self.app_secret:
            raise ValueError("Feishu app_id and app_secret are required")

    def authenticate(self) -> bool:
        """
        Authenticate with Feishu OpenAPI and obtain access token

        Returns:
            True if authentication successful
        """
        try:
            # Check if token is still valid
            if self.access_token and time.time() < self.token_expires_at:
                return True

            # Request new token
            payload = {
                "app_id": self.app_id,
                "app_secret": self.app_secret
            }

            response = requests.post(self.AUTH_URL, json=payload)
            response.raise_for_status()

            data = response.json()
            if data.get("code") == 0:
                self.access_token = data["tenant_access_token"]
                expire_seconds = data.get("expire", 7200) - 300  # 5 min buffer
                self.token_expires_at = time.time() + expire_seconds

                logger.info("Successfully authenticated with Feishu API")
                return True
            else:
                logger.error(f"Feishu authentication failed: {data.get('msg')}")
                return False

        except Exception as e:
            logger.error(f"Failed to authenticate with Feishu: {e}")
            return False

    def _get_headers(self) -> Dict[str, str]:
        """Get request headers with authentication token"""
        if not self.access_token or time.time() >= self.token_expires_at:
            self.authenticate()

        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

    def create_table(self, table_name: Optional[str] = None) -> Optional[str]:
        """
        Create a new multi-dimensional table

        Args:
            table_name: Table name (defaults to timestamped name)

        Returns:
            App token of created table or None if failed
        """
        try:
            if not self.authenticate():
                return None

            # Generate table name
            if not table_name:
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
                table_name = f"{self.table_prefix} - {timestamp}"

            # Create bitable app
            create_url = f"{self.BITABLE_URL}/apps"

            payload = {
                "name": table_name,
                "folder_token": self.folder_token
            } if self.folder_token else {
                "name": table_name
            }

            response = requests.post(
                create_url,
                headers=self._get_headers(),
                json=payload
            )
            response.raise_for_status()

            data = response.json()
            if data.get("code") == 0:
                app_token = data["data"]["app"]["app_token"]
                self.current_app_token = app_token

                # Store in cache
                self.table_cache[app_token] = {
                    "name": table_name,
                    "created_at": get_timestamp(),
                    "table_id": None
                }

                logger.info(f"Created Feishu table: {table_name} (token: {app_token})")
                return app_token
            else:
                logger.error(f"Failed to create table: {data.get('msg')}")
                return None

        except Exception as e:
            logger.error(f"Failed to create Feishu table: {e}")
            return None

    def setup_schema(self, app_token: str) -> bool:
        """
        Setup table schema with all required fields

        Args:
            app_token: Bitable app token

        Returns:
            True if schema setup successful
        """
        try:
            if not self.authenticate():
                return False

            # Get default table ID
            tables_url = f"{self.BITABLE_URL}/apps/{app_token}/tables"
            response = requests.get(tables_url, headers=self._get_headers())
            response.raise_for_status()

            data = response.json()
            if data.get("code") != 0:
                logger.error(f"Failed to get tables: {data.get('msg')}")
                return False

            # Use first table (default table created with app)
            if not data["data"]["items"]:
                logger.error("No tables found in app")
                return False

            table_id = data["data"]["items"][0]["table_id"]
            self.current_table_id = table_id

            # Update cache
            if app_token in self.table_cache:
                self.table_cache[app_token]["table_id"] = table_id

            # Define field schema matching the reference screenshot
            fields_schema = [
                # Account identification
                {"field_name": "账号名称", "type": self.FIELD_TYPES["text"]},  # Account name for multi-account support

                # Basic fields
                {"field_name": "文章标题", "type": self.FIELD_TYPES["text"]},
                {"field_name": "发布日期", "type": self.FIELD_TYPES["date"]},
                {"field_name": "月份", "type": self.FIELD_TYPES["text"]},  # For grouping

                # Basic metrics
                {"field_name": "阅读量", "type": self.FIELD_TYPES["number"]},
                {"field_name": "分享量", "type": self.FIELD_TYPES["number"]},
                {"field_name": "点赞量", "type": self.FIELD_TYPES["number"]},
                {"field_name": "收藏量", "type": self.FIELD_TYPES["number"]},

                # Percentage metrics (using number type to avoid API issues)
                {"field_name": "送达率", "type": self.FIELD_TYPES["number"]},
                {"field_name": "阅完率", "type": self.FIELD_TYPES["number"]},
                {"field_name": "首次分享率", "type": self.FIELD_TYPES["number"]},

                # Sharing metrics
                {"field_name": "首次分享数", "type": self.FIELD_TYPES["number"]},
                {"field_name": "次日转载比", "type": self.FIELD_TYPES["number"]},
                {"field_name": "次日分享", "type": self.FIELD_TYPES["number"]},
                {"field_name": "次日喜欢", "type": self.FIELD_TYPES["number"]},

                # Additional fields
                {"field_name": "文章链接", "type": self.FIELD_TYPES["link"]},
                {"field_name": "文章ID", "type": self.FIELD_TYPES["text"]}
            ]

            # Create fields
            fields_url = f"{self.BITABLE_URL}/apps/{app_token}/tables/{table_id}/fields"
            self.field_mappings[table_id] = {}

            for field_config in fields_schema:
                try:
                    response = requests.post(
                        fields_url,
                        headers=self._get_headers(),
                        json=field_config
                    )

                    if response.status_code == 200:
                        field_data = response.json()
                        if field_data.get("code") == 0:
                            field_id = field_data["data"]["field"]["field_id"]
                            field_name = field_config["field_name"]
                            self.field_mappings[table_id][field_name] = field_id
                            logger.debug(f"Created field: {field_name}")

                except Exception as e:
                    logger.warning(f"Failed to create field {field_config['field_name']}: {e}")
                    continue

            logger.info(f"Schema setup completed for table {table_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to setup table schema: {e}")
            return False

    def bulk_sync(self, app_token: str, table_id: str, records: List[Dict[str, Any]],
                  batch_size: int = 100) -> Dict[str, Any]:
        """
        Bulk synchronize records to Feishu table

        Args:
            app_token: Bitable app token
            table_id: Table ID
            records: List of records to sync
            batch_size: Number of records per batch

        Returns:
            Sync results dictionary
        """
        results = {
            "success": False,
            "total_records": len(records),
            "synced_records": 0,
            "failed_records": 0,
            "errors": []
        }

        if not records:
            logger.warning("No records to sync")
            return results

        try:
            if not self.authenticate():
                results["errors"].append("Authentication failed")
                return results

            # Process records in batches
            for i in range(0, len(records), batch_size):
                batch = records[i:i + batch_size]
                batch_result = self._sync_batch(app_token, table_id, batch)

                if batch_result["success"]:
                    results["synced_records"] += batch_result["synced"]
                else:
                    results["failed_records"] += len(batch)
                    results["errors"].extend(batch_result.get("errors", []))

                # Add delay to avoid rate limiting
                time.sleep(0.5)

            results["success"] = results["synced_records"] > 0

            logger.info(f"Bulk sync completed: {results['synced_records']}/{results['total_records']} records synced")

        except Exception as e:
            logger.error(f"Bulk sync failed: {e}")
            results["errors"].append(str(e))

        return results

    def _sync_batch(self, app_token: str, table_id: str, batch: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Sync a single batch of records

        Args:
            app_token: Bitable app token
            table_id: Table ID
            batch: Batch of records

        Returns:
            Batch sync results
        """
        result = {
            "success": False,
            "synced": 0,
            "errors": []
        }

        try:
            # Convert records to Feishu format
            feishu_records = []
            for record in batch:
                feishu_record = self._convert_to_feishu_record(record, table_id)
                if feishu_record:
                    # Check if record is already in proper Feishu format with 'fields'
                    if 'fields' in feishu_record:
                        feishu_records.append(feishu_record)
                    else:
                        feishu_records.append({"fields": feishu_record})

            if not feishu_records:
                result["errors"].append("No valid records in batch")
                return result

            # Create records in Feishu
            create_url = f"{self.BITABLE_URL}/apps/{app_token}/tables/{table_id}/records/batch_create"

            payload = {"records": feishu_records}

            logger.debug(f"Sending batch to Feishu: {len(feishu_records)} records")
            logger.debug(f"API URL: {create_url}")
            logger.debug(f"First record sample: {feishu_records[0] if feishu_records else 'None'}")

            response = requests.post(
                create_url,
                headers=self._get_headers(),
                json=payload
            )

            logger.debug(f"Response status: {response.status_code}")
            logger.debug(f"Response content: {response.text[:500]}")

            if response.status_code == 200:
                data = response.json()
                if data.get("code") == 0:
                    result["success"] = True
                    result["synced"] = len(data["data"]["records"])
                    logger.info(f"Successfully synced {result['synced']} records")
                else:
                    error_msg = f"API error: {data.get('msg')}"
                    logger.error(error_msg)
                    result["errors"].append(error_msg)
            else:
                error_msg = f"HTTP error: {response.status_code} - {response.text}"
                logger.error(error_msg)
                result["errors"].append(error_msg)

        except Exception as e:
            logger.error(f"Batch sync failed: {e}")
            result["errors"].append(str(e))

        return result

    def _convert_to_feishu_record(self, record: Dict[str, Any], table_id: str) -> Optional[Dict[str, Any]]:
        """
        Convert local record format to Feishu record format

        Args:
            record: Local record dictionary
            table_id: Table ID for field mappings

        Returns:
            Feishu formatted record or None if conversion fails
        """
        try:
            # Check if record is already in Feishu format (has 'fields' key)
            if 'fields' in record:
                logger.debug("Record already in Feishu format, returning as-is")
                return record

            # Extract month from publish date for grouping
            publish_date = record.get("publish_date", "")
            month = ""
            if publish_date and len(publish_date) >= 7:
                # Convert to YYYY-MM format for month grouping
                month = publish_date[:7]

            # Map local fields to Feishu fields
            feishu_record = {
                "账号名称": record.get("account_name", ""),  # Account name field
                "文章标题": record.get("title", ""),
                "发布日期": self._format_date_for_feishu(publish_date),
                "月份": month,

                # Basic metrics
                "阅读量": record.get("read_count", 0),
                "分享量": record.get("share_count", 0),
                "点赞量": record.get("like_count", 0),
                "收藏量": record.get("collect_count", 0),

                # Percentage metrics (stored as numbers, not percentages)
                "送达率": record.get("delivery_rate", 0),
                "阅完率": record.get("completion_rate", 0),
                "首次分享率": record.get("first_share_rate", 0),

                # Sharing metrics
                "首次分享数": record.get("first_share_count", 0),
                "次日转载比": record.get("next_day_share_ratio", 0),
                "次日分享": record.get("next_day_share_count", 0),
                "次日喜欢": record.get("next_day_like_count", 0),

                # Additional fields
                "文章ID": record.get("article_id", "")
            }

            # Add article URL if available
            if record.get("article_url"):
                feishu_record["文章链接"] = {
                    "link": record["article_url"],
                    "text": "查看原文"
                }

            return feishu_record

        except Exception as e:
            logger.error(f"Failed to convert record: {e}")
            return None

    def _convert_percentage(self, value: Union[int, float]) -> float:
        """
        Convert percentage value to Feishu format (0-1 range)

        Args:
            value: Percentage value (0-100 or 0-1)

        Returns:
            Value in 0-1 range
        """
        if value > 1:
            # Value is in 0-100 range, convert to 0-1
            return value / 100.0
        return value

    def _format_date_for_feishu(self, date_str: str) -> int:
        """
        Convert date string to Feishu timestamp (milliseconds)

        Args:
            date_str: Date string in various formats

        Returns:
            Timestamp in milliseconds
        """
        try:
            # Parse different date formats
            for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d"]:
                try:
                    dt = datetime.strptime(date_str, fmt)
                    return int(dt.timestamp() * 1000)
                except:
                    continue

            # If no format matches, return current timestamp
            return int(time.time() * 1000)

        except:
            return int(time.time() * 1000)

    def update_records(self, app_token: str, table_id: str,
                      records: List[Dict[str, Any]],
                      match_field: str = "article_id") -> Dict[str, Any]:
        """
        Update existing records in Feishu table

        Args:
            app_token: Bitable app token
            table_id: Table ID
            records: Records to update
            match_field: Field to match records (default: article_id)

        Returns:
            Update results
        """
        results = {
            "success": False,
            "total_records": len(records),
            "updated_records": 0,
            "failed_records": 0,
            "errors": []
        }

        try:
            if not self.authenticate():
                results["errors"].append("Authentication failed")
                return results

            # First, get existing records to find matches
            existing_records = self._get_existing_records(app_token, table_id)

            # Create mapping of match field to record ID
            record_map = {}
            for existing in existing_records:
                match_value = existing.get("fields", {}).get(self._get_feishu_field_name(match_field))
                if match_value:
                    record_map[match_value] = existing["record_id"]

            # Update records that exist
            for record in records:
                match_value = record.get(match_field)
                if match_value and match_value in record_map:
                    record_id = record_map[match_value]
                    if self._update_single_record(app_token, table_id, record_id, record):
                        results["updated_records"] += 1
                    else:
                        results["failed_records"] += 1
                else:
                    # Record doesn't exist, could create it instead
                    logger.debug(f"Record with {match_field}={match_value} not found for update")

            results["success"] = results["updated_records"] > 0
            logger.info(f"Update completed: {results['updated_records']}/{results['total_records']} records updated")

        except Exception as e:
            logger.error(f"Failed to update records: {e}")
            results["errors"].append(str(e))

        return results

    def _get_existing_records(self, app_token: str, table_id: str,
                             page_size: int = 500) -> List[Dict[str, Any]]:
        """
        Get existing records from Feishu table

        Args:
            app_token: Bitable app token
            table_id: Table ID
            page_size: Records per page

        Returns:
            List of existing records
        """
        records = []
        page_token = None

        try:
            while True:
                url = f"{self.BITABLE_URL}/apps/{app_token}/tables/{table_id}/records"
                params = {"page_size": page_size}
                if page_token:
                    params["page_token"] = page_token

                response = requests.get(url, headers=self._get_headers(), params=params)

                if response.status_code == 200:
                    data = response.json()
                    if data.get("code") == 0:
                        records.extend(data["data"]["items"])

                        if not data["data"]["has_more"]:
                            break
                        page_token = data["data"]["page_token"]
                    else:
                        break
                else:
                    break

        except Exception as e:
            logger.error(f"Failed to get existing records: {e}")

        return records

    def _update_single_record(self, app_token: str, table_id: str,
                             record_id: str, record: Dict[str, Any]) -> bool:
        """
        Update a single record in Feishu table

        Args:
            app_token: Bitable app token
            table_id: Table ID
            record_id: Record ID to update
            record: New record data

        Returns:
            True if update successful
        """
        try:
            # Convert record to Feishu format
            feishu_record = self._convert_to_feishu_record(record, table_id)
            if not feishu_record:
                return False

            # Update sync status
            feishu_record["同步状态"] = "已同步"
            feishu_record["数据更新时间"] = self._format_date_for_feishu(get_timestamp())

            # Update record
            url = f"{self.BITABLE_URL}/apps/{app_token}/tables/{table_id}/records/{record_id}"
            payload = {"fields": feishu_record}

            response = requests.put(
                url,
                headers=self._get_headers(),
                json=payload
            )

            if response.status_code == 200:
                data = response.json()
                return data.get("code") == 0

        except Exception as e:
            logger.error(f"Failed to update single record: {e}")

        return False

    def _get_feishu_field_name(self, local_field: str) -> str:
        """
        Map local field name to Feishu field name

        Args:
            local_field: Local field name

        Returns:
            Feishu field name
        """
        field_mapping = {
            "article_id": "文章ID",
            "title": "文章标题",
            "publish_date": "发布日期",
            "read_count": "阅读量",
            "like_count": "点赞量",
            "share_count": "分享量",
            "collect_count": "收藏量",
            "delivery_rate": "送达率",
            "completion_rate": "阅完率",
            "first_share_rate": "首次分享率",
            "first_share_count": "首次分享数",
            "next_day_share_ratio": "次日转载比",
            "next_day_share_count": "次日分享",
            "next_day_like_count": "次日喜欢"
        }

        return field_mapping.get(local_field, local_field)

    def get_table_url(self, app_token: str) -> str:
        """
        Get the URL to view the table in Feishu

        Args:
            app_token: Bitable app token

        Returns:
            Table URL
        """
        return f"https://feishu.cn/base/{app_token}"

    def create_table(self, name: str, fields: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Create a new multi-dimensional table with custom fields

        Args:
            name: Table name
            fields: Field definitions [{'field_name': str, 'field_type': int}]

        Returns:
            Dictionary with success status and table_token
        """
        try:
            if not self.authenticate():
                return {'success': False, 'error': 'Authentication failed'}

            # Create bitable app
            create_url = f"{self.BITABLE_URL}/apps"

            payload = {
                "name": name,
                "folder_token": self.folder_token
            } if self.folder_token else {
                "name": name
            }

            response = requests.post(
                create_url,
                headers=self._get_headers(),
                json=payload
            )
            response.raise_for_status()

            data = response.json()
            if data.get("code") != 0:
                return {'success': False, 'error': data.get('msg', 'Unknown error')}

            app_token = data["data"]["app"]["app_token"]

            # Get default table ID
            tables_url = f"{self.BITABLE_URL}/apps/{app_token}/tables"
            response = requests.get(tables_url, headers=self._get_headers())
            response.raise_for_status()

            data = response.json()
            if data.get("code") != 0 or not data["data"]["items"]:
                return {'success': False, 'error': 'Failed to get table ID'}

            table_id = data["data"]["items"][0]["table_id"]

            # Setup custom fields
            success = self._setup_custom_fields(app_token, table_id, fields)
            if not success:
                return {'success': False, 'error': 'Failed to setup fields'}

            logger.info(f"Created Feishu table: {name} (token: {app_token})")
            return {
                'success': True,
                'table_token': app_token,
                'table_id': table_id
            }

        except Exception as e:
            logger.error(f"Failed to create Feishu table: {e}")
            return {'success': False, 'error': str(e)}

    def _setup_custom_fields(self, app_token: str, table_id: str, fields: List[Dict[str, Any]]) -> bool:
        """
        Setup custom fields for a table

        Args:
            app_token: App token
            table_id: Table ID
            fields: Field definitions

        Returns:
            True if successful
        """
        try:
            # Add fields one by one
            for field in fields:
                field_url = f"{self.BITABLE_URL}/apps/{app_token}/tables/{table_id}/fields"

                payload = {
                    "field_name": field['field_name'],
                    "type": field['field_type']
                }

                response = requests.post(
                    field_url,
                    headers=self._get_headers(),
                    json=payload
                )

                if response.status_code == 200:
                    data = response.json()
                    if data.get("code") == 0:
                        logger.info(f"Added field: {field['field_name']}")
                    else:
                        logger.warning(f"Failed to add field {field['field_name']}: {data.get('msg')}")
                else:
                    logger.warning(f"Failed to add field {field['field_name']}: HTTP {response.status_code}")

                # Small delay between field creations
                time.sleep(0.2)

            return True

        except Exception as e:
            logger.error(f"Failed to setup custom fields: {e}")
            return False

    def batch_add_records(self, table_token: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Batch add records to a table (alias for bulk_sync with auto table ID detection)

        Args:
            table_token: App token
            records: Records to add

        Returns:
            Sync result
        """
        try:
            # Get table ID
            tables_url = f"{self.BITABLE_URL}/apps/{table_token}/tables"
            response = requests.get(tables_url, headers=self._get_headers())
            response.raise_for_status()

            data = response.json()
            if data.get("code") != 0 or not data["data"]["items"]:
                return {'success': False, 'error': 'Failed to get table ID'}

            table_id = data["data"]["items"][0]["table_id"]

            # Use bulk_sync
            return self.bulk_sync(table_token, table_id, records)

        except Exception as e:
            logger.error(f"Failed to batch add records: {e}")
            return {'success': False, 'error': str(e)}