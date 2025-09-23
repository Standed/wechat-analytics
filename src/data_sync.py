"""
Data synchronization module for Feishu integration
Handles conflict resolution, sync status tracking, and batch operations
"""
import os
import json
import sqlite3
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from pathlib import Path
from loguru import logger

from config.settings import DataConfig
from src.feishu_client import FeishuClient
from src.local_storage import LocalStorage
from src.utils import get_timestamp


class DataSync:
    """
    Data synchronization manager for Feishu integration

    Features:
    - Intelligent conflict resolution
    - Sync status tracking and management
    - Batch synchronization with optimization
    - Incremental updates
    - Error recovery and retry logic
    """

    # Sync status definitions
    SYNC_STATUS = {
        "PENDING": "pending",
        "IN_PROGRESS": "in_progress",
        "COMPLETED": "completed",
        "FAILED": "failed",
        "CONFLICT": "conflict"
    }

    # Conflict resolution strategies
    CONFLICT_STRATEGIES = {
        "LOCAL_WINS": "local_wins",      # Always use local data
        "REMOTE_WINS": "remote_wins",    # Always use remote data
        "NEWEST_WINS": "newest_wins",    # Use most recently updated
        "MERGE": "merge"                 # Merge both datasets
    }

    def __init__(self, feishu_client: Optional[FeishuClient] = None,
                 local_storage: Optional[LocalStorage] = None):
        """
        Initialize DataSync

        Args:
            feishu_client: Feishu client instance
            local_storage: Local storage instance
        """
        self.feishu_client = feishu_client or FeishuClient()
        self.local_storage = local_storage or LocalStorage()

        # Sync configuration
        self.batch_size = int(os.getenv("FEISHU_SYNC_BATCH_SIZE", "100"))
        self.conflict_strategy = os.getenv("SYNC_CONFLICT_STRATEGY", self.CONFLICT_STRATEGIES["NEWEST_WINS"])

        # Sync state tracking
        self.sync_state_file = DataConfig.DATA_DIR / "sync_state.json"
        self.sync_state = self._load_sync_state()

        # Table tracking
        self.table_mapping_file = DataConfig.DATA_DIR / "table_mapping.json"
        self.table_mapping = self._load_table_mapping()

    def sync_to_feishu(self, date_filter: Optional[str] = None,
                       create_new_table: bool = False) -> Dict[str, Any]:
        """
        Main synchronization method to sync data to Feishu

        Args:
            date_filter: Optional date filter (e.g., '2024-09', 'last_30_days')
            create_new_table: Whether to create a new table or use existing

        Returns:
            Sync results dictionary
        """
        results = {
            "success": False,
            "start_time": get_timestamp(),
            "end_time": None,
            "total_records": 0,
            "synced_records": 0,
            "updated_records": 0,
            "failed_records": 0,
            "conflicts_resolved": 0,
            "table_url": None,
            "errors": []
        }

        try:
            # Update sync state
            self._update_sync_state("sync_to_feishu", self.SYNC_STATUS["IN_PROGRESS"])

            # Get or create Feishu table
            app_token, table_id = self._get_or_create_table(create_new_table)
            if not app_token or not table_id:
                raise Exception("Failed to get or create Feishu table")

            results["table_url"] = self.feishu_client.get_table_url(app_token)

            # Fetch local data
            local_records = self._fetch_local_records(date_filter)
            results["total_records"] = len(local_records)

            if not local_records:
                logger.warning("No records found to sync")
                results["success"] = True
                return results

            logger.info(f"Found {len(local_records)} records to sync")

            # Check for existing records and handle conflicts
            existing_records = self._get_existing_feishu_records(app_token, table_id)
            new_records, update_records, conflicts = self._classify_records(
                local_records, existing_records
            )

            # Handle conflicts
            if conflicts:
                resolved_conflicts = self.handle_conflicts(
                    conflicts, self.conflict_strategy
                )
                results["conflicts_resolved"] = len(resolved_conflicts)

                # Reclassify after conflict resolution
                for record in resolved_conflicts:
                    if record.get("_action") == "update":
                        update_records.append(record)
                    else:
                        new_records.append(record)

            # Sync new records
            if new_records:
                sync_result = self.feishu_client.bulk_sync(
                    app_token, table_id, new_records, self.batch_size
                )
                results["synced_records"] = sync_result.get("synced_records", 0)
                results["failed_records"] += sync_result.get("failed_records", 0)
                if sync_result.get("errors"):
                    results["errors"].extend(sync_result["errors"])

            # Update existing records
            if update_records:
                update_result = self.feishu_client.update_records(
                    app_token, table_id, update_records
                )
                results["updated_records"] = update_result.get("updated_records", 0)
                results["failed_records"] += update_result.get("failed_records", 0)
                if update_result.get("errors"):
                    results["errors"].extend(update_result["errors"])

            # Track sync status for each record
            self._track_record_sync_status(local_records, results)

            # Update sync state
            self._update_sync_state("sync_to_feishu", self.SYNC_STATUS["COMPLETED"], results)

            results["success"] = True
            results["end_time"] = get_timestamp()

            logger.info(f"Sync completed: {results['synced_records']} new, "
                       f"{results['updated_records']} updated, "
                       f"{results['failed_records']} failed")

        except Exception as e:
            logger.error(f"Sync to Feishu failed: {e}")
            results["errors"].append(str(e))
            self._update_sync_state("sync_to_feishu", self.SYNC_STATUS["FAILED"], results)
            results["end_time"] = get_timestamp()

        return results

    def _get_or_create_table(self, create_new: bool = False) -> Tuple[Optional[str], Optional[str]]:
        """
        Get existing or create new Feishu table

        Args:
            create_new: Force create new table

        Returns:
            Tuple of (app_token, table_id)
        """
        try:
            # Check for existing table mapping if not creating new
            if not create_new and self.table_mapping.get("current_table"):
                current = self.table_mapping["current_table"]
                app_token = current.get("app_token")
                table_id = current.get("table_id")

                if app_token and table_id:
                    logger.info(f"Using existing table: {app_token}/{table_id}")
                    return app_token, table_id

            # Create new table
            logger.info("Creating new Feishu table")
            # Default fields for basic WeChat analytics table
            default_fields = [
                {'field_name': '文章标题', 'field_type': 1},  # Text
                {'field_name': '发布日期', 'field_type': 5},  # Date
                {'field_name': '阅读量', 'field_type': 2},   # Number
                {'field_name': '分享量', 'field_type': 2},   # Number
            ]
            result = self.feishu_client.create_table("WeChat Analytics", default_fields)
            if not result or not result.get('success'):
                raise Exception(f"Failed to create Feishu table: {result.get('error', 'Unknown error') if result else 'No response'}")

            app_token = result['table_token']
            table_id = result['table_id']

            # Setup schema
            if not self.feishu_client.setup_schema(app_token):
                raise Exception("Failed to setup table schema")

            # Update table mapping
            self.table_mapping["current_table"] = {
                "app_token": app_token,
                "table_id": table_id,
                "created_at": get_timestamp(),
                "last_sync": None
            }

            # Keep history of tables
            if "history" not in self.table_mapping:
                self.table_mapping["history"] = []

            self.table_mapping["history"].append({
                "app_token": app_token,
                "table_id": table_id,
                "created_at": get_timestamp()
            })

            self._save_table_mapping()

            logger.info(f"Created new table: {app_token}/{table_id}")
            return app_token, table_id

        except Exception as e:
            logger.error(f"Failed to get or create table: {e}")
            return None, None

    def _fetch_local_records(self, date_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Fetch records from local storage

        Args:
            date_filter: Optional date filter

        Returns:
            List of records
        """
        try:
            with sqlite3.connect(self.local_storage.db_path) as conn:
                conn.row_factory = sqlite3.Row

                # Build query with optional filter
                query = """
                    SELECT * FROM articles
                    WHERE is_validated = 1 AND is_cleaned = 1
                """
                params = []

                if date_filter:
                    if date_filter == 'last_30_days':
                        cutoff_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
                        query += " AND publish_date >= ?"
                        params.append(cutoff_date)
                    elif date_filter == 'last_week':
                        cutoff_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
                        query += " AND publish_date >= ?"
                        params.append(cutoff_date)
                    elif len(date_filter) == 7 and '-' in date_filter:  # YYYY-MM format
                        query += " AND publish_date LIKE ?"
                        params.append(f"{date_filter}%")

                query += " ORDER BY publish_date DESC"

                cursor = conn.execute(query, params)
                rows = cursor.fetchall()

                # Convert rows to dictionaries
                records = []
                for row in rows:
                    record = dict(row)
                    # Parse JSON fields
                    if record.get('read_time_distribution'):
                        try:
                            record['read_time_distribution'] = json.loads(record['read_time_distribution'])
                        except:
                            record['read_time_distribution'] = {}

                    records.append(record)

                return records

        except Exception as e:
            logger.error(f"Failed to fetch local records: {e}")
            return []

    def _get_existing_feishu_records(self, app_token: str, table_id: str) -> Dict[str, Dict[str, Any]]:
        """
        Get existing records from Feishu table

        Args:
            app_token: Bitable app token
            table_id: Table ID

        Returns:
            Dictionary mapping article_id to record data
        """
        try:
            records = self.feishu_client._get_existing_records(app_token, table_id)

            # Create mapping by article_id
            record_map = {}
            for record in records:
                article_id = record.get("fields", {}).get("文章ID")
                if article_id:
                    record_map[article_id] = record

            return record_map

        except Exception as e:
            logger.error(f"Failed to get existing Feishu records: {e}")
            return {}

    def _classify_records(self, local_records: List[Dict[str, Any]],
                         existing_records: Dict[str, Dict[str, Any]]) -> Tuple[List, List, List]:
        """
        Classify records into new, update, and conflict categories

        Args:
            local_records: Local records
            existing_records: Existing Feishu records mapped by article_id

        Returns:
            Tuple of (new_records, update_records, conflicts)
        """
        new_records = []
        update_records = []
        conflicts = []

        for record in local_records:
            article_id = record.get("article_id")

            if not article_id:
                # Generate article ID if missing
                import hashlib
                content = f"{record.get('title', '')}_{record.get('publish_date', '')}"
                article_id = hashlib.md5(content.encode()).hexdigest()[:16]
                record["article_id"] = article_id

            if article_id in existing_records:
                # Check if update is needed
                existing = existing_records[article_id]
                if self._needs_update(record, existing):
                    # Check for conflicts
                    if self._has_conflict(record, existing):
                        conflicts.append({
                            "local": record,
                            "remote": existing,
                            "article_id": article_id
                        })
                    else:
                        update_records.append(record)
            else:
                new_records.append(record)

        return new_records, update_records, conflicts

    def _needs_update(self, local_record: Dict[str, Any],
                     remote_record: Dict[str, Any]) -> bool:
        """
        Check if a record needs updating

        Args:
            local_record: Local record data
            remote_record: Remote Feishu record data

        Returns:
            True if update needed
        """
        # Compare key metrics
        fields = remote_record.get("fields", {})

        metrics_to_compare = [
            ("read_count", "阅读量"),
            ("like_count", "点赞量"),
            ("share_count", "分享量"),
            ("completion_rate", "阅完率"),
            ("delivery_rate", "送达率")
        ]

        for local_field, remote_field in metrics_to_compare:
            local_value = local_record.get(local_field, 0)
            remote_value = fields.get(remote_field, 0)

            # Handle percentage conversion
            if "rate" in local_field:
                # Convert remote percentage (0-1) to local format (0-100) for comparison
                remote_value = remote_value * 100 if remote_value <= 1 else remote_value

            if abs(local_value - remote_value) > 0.01:  # Small threshold for floating point
                return True

        return False

    def _has_conflict(self, local_record: Dict[str, Any],
                     remote_record: Dict[str, Any]) -> bool:
        """
        Check if there's a conflict between local and remote records

        Args:
            local_record: Local record data
            remote_record: Remote Feishu record data

        Returns:
            True if conflict detected
        """
        # Check if both have been updated recently
        local_update = local_record.get("last_updated", "")
        remote_update = remote_record.get("fields", {}).get("数据更新时间", 0)

        if not local_update or not remote_update:
            return False

        try:
            # Convert timestamps for comparison
            local_time = datetime.strptime(local_update, "%Y-%m-%d %H:%M:%S")

            # Feishu timestamp is in milliseconds
            if isinstance(remote_update, (int, float)):
                remote_time = datetime.fromtimestamp(remote_update / 1000)
            else:
                return False

            # If both updated within last hour, consider it a conflict
            time_diff = abs((local_time - remote_time).total_seconds())
            return time_diff < 3600  # 1 hour threshold

        except:
            return False

    def handle_conflicts(self, conflicts: List[Dict[str, Any]],
                        strategy: str = None) -> List[Dict[str, Any]]:
        """
        Handle data conflicts between local and remote records

        Args:
            conflicts: List of conflict dictionaries
            strategy: Conflict resolution strategy

        Returns:
            List of resolved records
        """
        if not conflicts:
            return []

        strategy = strategy or self.conflict_strategy
        resolved_records = []

        logger.info(f"Resolving {len(conflicts)} conflicts using strategy: {strategy}")

        for conflict in conflicts:
            local = conflict["local"]
            remote = conflict["remote"]
            article_id = conflict["article_id"]

            try:
                if strategy == self.CONFLICT_STRATEGIES["LOCAL_WINS"]:
                    # Use local data
                    resolved = local.copy()
                    resolved["_action"] = "update"

                elif strategy == self.CONFLICT_STRATEGIES["REMOTE_WINS"]:
                    # Skip update, keep remote data
                    continue

                elif strategy == self.CONFLICT_STRATEGIES["NEWEST_WINS"]:
                    # Compare timestamps and use newest
                    resolved = self._resolve_by_newest(local, remote)
                    if resolved:
                        resolved["_action"] = "update"
                    else:
                        continue

                elif strategy == self.CONFLICT_STRATEGIES["MERGE"]:
                    # Merge data, typically keeping higher metrics
                    resolved = self._merge_records(local, remote)
                    resolved["_action"] = "update"

                else:
                    # Default to local wins
                    resolved = local.copy()
                    resolved["_action"] = "update"

                resolved_records.append(resolved)
                logger.debug(f"Resolved conflict for article: {article_id}")

            except Exception as e:
                logger.error(f"Failed to resolve conflict for {article_id}: {e}")
                # Default to local data on error
                resolved_records.append(local)

        logger.info(f"Resolved {len(resolved_records)} conflicts")
        return resolved_records

    def _resolve_by_newest(self, local: Dict[str, Any],
                          remote: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Resolve conflict by using the newest data

        Args:
            local: Local record
            remote: Remote record

        Returns:
            Newest record or None
        """
        try:
            local_time = datetime.strptime(
                local.get("last_updated", "1970-01-01"),
                "%Y-%m-%d %H:%M:%S"
            )

            remote_timestamp = remote.get("fields", {}).get("数据更新时间", 0)
            if isinstance(remote_timestamp, (int, float)):
                remote_time = datetime.fromtimestamp(remote_timestamp / 1000)
            else:
                return local

            return local if local_time >= remote_time else None

        except:
            return local

    def _merge_records(self, local: Dict[str, Any],
                      remote: Dict[str, Any]) -> Dict[str, Any]:
        """
        Merge local and remote records, keeping higher metrics

        Args:
            local: Local record
            remote: Remote record

        Returns:
            Merged record
        """
        merged = local.copy()
        fields = remote.get("fields", {})

        # Merge metrics by keeping the higher values
        metric_mappings = [
            ("read_count", "阅读量"),
            ("like_count", "点赞量"),
            ("share_count", "分享量"),
            ("first_share_count", "首次分享数"),
            ("next_day_share_count", "次日分享"),
            ("next_day_like_count", "次日喜欢")
        ]

        for local_field, remote_field in metric_mappings:
            local_value = local.get(local_field, 0)
            remote_value = fields.get(remote_field, 0)

            # Use the higher value
            merged[local_field] = max(local_value, remote_value)

        # For rates, use the most recent or average
        rate_mappings = [
            ("completion_rate", "阅完率"),
            ("delivery_rate", "送达率"),
            ("first_share_rate", "首次分享率"),
            ("next_day_share_ratio", "次日转载比")
        ]

        for local_field, remote_field in rate_mappings:
            local_value = local.get(local_field, 0)
            remote_value = fields.get(remote_field, 0)

            # Convert remote percentage if needed
            if remote_value <= 1:
                remote_value = remote_value * 100

            # Average the rates
            merged[local_field] = (local_value + remote_value) / 2

        return merged

    def track_sync_status(self, record_id: str, status: str,
                         details: Optional[Dict[str, Any]] = None) -> None:
        """
        Track sync status for individual records

        Args:
            record_id: Record identifier
            status: Sync status
            details: Additional details
        """
        try:
            # Update database with sync status
            with sqlite3.connect(self.local_storage.db_path) as conn:
                # Check if sync_status table exists, create if not
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS sync_status (
                        record_id TEXT PRIMARY KEY,
                        sync_status TEXT,
                        last_sync_time TEXT,
                        sync_details TEXT,
                        error_message TEXT
                    )
                """)

                # Update or insert sync status
                conn.execute("""
                    INSERT OR REPLACE INTO sync_status
                    (record_id, sync_status, last_sync_time, sync_details, error_message)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    record_id,
                    status,
                    get_timestamp(),
                    json.dumps(details) if details else None,
                    details.get("error") if details else None
                ))

                conn.commit()

        except Exception as e:
            logger.error(f"Failed to track sync status for {record_id}: {e}")

    def _track_record_sync_status(self, records: List[Dict[str, Any]],
                                  results: Dict[str, Any]) -> None:
        """
        Track sync status for multiple records

        Args:
            records: List of records
            results: Sync results
        """
        for record in records:
            record_id = record.get("article_id", record.get("id"))
            if record_id:
                if results.get("success"):
                    self.track_sync_status(record_id, "synced")
                else:
                    self.track_sync_status(record_id, "failed", {
                        "errors": results.get("errors", [])
                    })

    def _load_sync_state(self) -> Dict[str, Any]:
        """Load sync state from file"""
        if self.sync_state_file.exists():
            try:
                with open(self.sync_state_file, 'r') as f:
                    return json.load(f)
            except:
                pass
        return {}

    def _save_sync_state(self) -> None:
        """Save sync state to file"""
        try:
            self.sync_state_file.parent.mkdir(exist_ok=True)
            with open(self.sync_state_file, 'w') as f:
                json.dump(self.sync_state, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Failed to save sync state: {e}")

    def _update_sync_state(self, operation: str, status: str,
                          details: Optional[Dict[str, Any]] = None) -> None:
        """Update and save sync state"""
        if operation not in self.sync_state:
            self.sync_state[operation] = {}

        self.sync_state[operation].update({
            "status": status,
            "last_updated": get_timestamp(),
            "details": details
        })

        self._save_sync_state()

    def _load_table_mapping(self) -> Dict[str, Any]:
        """Load table mapping from file"""
        if self.table_mapping_file.exists():
            try:
                with open(self.table_mapping_file, 'r') as f:
                    return json.load(f)
            except:
                pass
        return {}

    def _save_table_mapping(self) -> None:
        """Save table mapping to file"""
        try:
            self.table_mapping_file.parent.mkdir(exist_ok=True)
            with open(self.table_mapping_file, 'w') as f:
                json.dump(self.table_mapping, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"Failed to save table mapping: {e}")

    def retry_failed_records(self) -> Dict[str, Any]:
        """
        Retry synchronization of previously failed records

        Returns:
            Retry result dictionary
        """
        results = {
            "success": False,
            "retried_count": 0,
            "successful_count": 0,
            "still_failed_count": 0,
            "errors": []
        }

        try:
            # Get failed records from sync status
            with sqlite3.connect(self.local_storage.db_path) as conn:
                cursor = conn.execute("""
                    SELECT record_id FROM sync_status
                    WHERE sync_status = 'failed'
                """)
                failed_record_ids = [row[0] for row in cursor.fetchall()]

            if not failed_record_ids:
                logger.info("No failed records to retry")
                results["success"] = True
                return results

            results["retried_count"] = len(failed_record_ids)
            logger.info(f"Retrying {results['retried_count']} failed records")

            # Get the records from articles table
            placeholders = ','.join(['?' for _ in failed_record_ids])
            with sqlite3.connect(self.local_storage.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(f"""
                    SELECT * FROM articles
                    WHERE article_id IN ({placeholders})
                """, failed_record_ids)
                records = [dict(row) for row in cursor.fetchall()]

            if not records:
                logger.warning("Failed records not found in articles table")
                return results

            # Get or use existing table
            app_token, table_id = self._get_or_create_table(create_new=False)
            if not app_token or not table_id:
                results["errors"].append("Failed to get Feishu table")
                return results

            # Retry sync for these records
            sync_result = self.feishu_client.bulk_sync(
                app_token, table_id, records, self.batch_size
            )

            results["successful_count"] = sync_result.get("synced_records", 0)
            results["still_failed_count"] = sync_result.get("failed_records", 0)

            # Update sync status for successful retries
            for record in records[:results["successful_count"]]:
                self.track_sync_status(record.get("article_id"), "synced")

            results["success"] = results["successful_count"] > 0
            logger.info(f"Retry completed: {results['successful_count']} succeeded, "
                       f"{results['still_failed_count']} still failed")

        except Exception as e:
            logger.error(f"Failed to retry records: {e}")
            results["errors"].append(str(e))

        return results

    def get_sync_statistics(self) -> Dict[str, Any]:
        """
        Get synchronization statistics

        Returns:
            Dictionary with sync statistics
        """
        try:
            with sqlite3.connect(self.local_storage.db_path) as conn:
                # Check if sync_status table exists
                cursor = conn.execute("""
                    SELECT name FROM sqlite_master
                    WHERE type='table' AND name='sync_status'
                """)
                if not cursor.fetchone():
                    # Table doesn't exist, return empty stats
                    return {
                        "sync_status_counts": {},
                        "last_sync_time": None,
                        "current_table": self.table_mapping.get("current_table", {}),
                        "sync_state": self.sync_state,
                        "table_history_count": len(self.table_mapping.get("history", []))
                    }

                # Get sync status counts
                cursor = conn.execute("""
                    SELECT sync_status, COUNT(*) as count
                    FROM sync_status
                    GROUP BY sync_status
                """)
                status_counts = dict(cursor.fetchall())

                # Get last sync time
                cursor = conn.execute("""
                    SELECT MAX(last_sync_time) as last_sync
                    FROM sync_status
                """)
                last_sync = cursor.fetchone()[0]

                # Get current table info
                current_table = self.table_mapping.get("current_table", {})

                return {
                    "sync_status_counts": status_counts,
                    "last_sync_time": last_sync,
                    "current_table": current_table,
                    "sync_state": self.sync_state,
                    "table_history_count": len(self.table_mapping.get("history", []))
                }

        except Exception as e:
            logger.error(f"Failed to get sync statistics: {e}")
            return {}