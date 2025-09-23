"""
Main script for syncing WeChat Official Account data to Feishu Bitable
Orchestrates the complete data flow from extraction to synchronization
"""
import asyncio
import sys
from typing import Optional, Dict, Any
from datetime import datetime
from pathlib import Path
import argparse

from loguru import logger

from src.local_storage import LocalStorage
from src.feishu_client import FeishuClient
from src.data_sync import DataSync
from config.settings import LoggingConfig, DataConfig, FeishuConfig


def setup_logging():
    """Configure logging for the application"""
    logger.remove()  # Remove default handler
    logger.add(
        sys.stdout,
        format=LoggingConfig.LOG_FORMAT,
        level=LoggingConfig.LOG_LEVEL,
        colorize=True
    )
    logger.add(
        LoggingConfig.LOG_FILE,
        format=LoggingConfig.LOG_FORMAT,
        level=LoggingConfig.LOG_LEVEL,
        rotation="1 day",
        retention="7 days"
    )


def sync_data_to_feishu(
    full_sync: bool = False,
    batch_size: int = None,
    retry_failed: bool = False,
    date_filter: Optional[str] = None,
    create_new_table: bool = False
) -> Dict[str, Any]:
    """
    Sync WeChat data from SQLite to Feishu Bitable

    Args:
        full_sync: Whether to perform full sync or incremental
        batch_size: Custom batch size for sync operation
        retry_failed: Whether to retry previously failed records
        date_filter: Optional date filter (e.g., '2024-09', 'last_30_days')
        create_new_table: Whether to create a new table or use existing

    Returns:
        Sync result dictionary
    """
    logger.info("Starting Feishu synchronization process")

    try:
        # Initialize components
        storage = LocalStorage()
        feishu_client = FeishuClient()
        data_sync = DataSync(feishu_client, storage)

        # Use configured batch size if not specified
        if batch_size is None:
            batch_size = FeishuConfig.SYNC_BATCH_SIZE

        # Override batch size in DataSync
        data_sync.batch_size = batch_size

        # Retry failed records if requested
        if retry_failed:
            logger.info("Retrying failed records")
            retry_result = data_sync.retry_failed_records()
            logger.info(f"Retry result: {retry_result}")

        # Determine date filter for sync
        if full_sync:
            date_filter = None  # No filter for full sync
        elif not date_filter:
            date_filter = 'last_30_days'  # Default to last 30 days for incremental

        # Perform main sync
        sync_result = data_sync.sync_to_feishu(
            date_filter=date_filter,
            create_new_table=create_new_table
        )

        # Log sync status
        stats = data_sync.get_sync_statistics()
        logger.info(f"Sync status: Total synced: {sync_result.get('synced_records', 0)}, "
                   f"Updated: {sync_result.get('updated_records', 0)}, "
                   f"Failed: {sync_result.get('failed_records', 0)}")

        return sync_result

    except Exception as e:
        logger.error(f"Sync failed: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }


def continuous_sync(interval: int = None):
    """
    Run continuous synchronization at specified interval

    Args:
        interval: Sync interval in seconds (defaults to config)
    """
    if interval is None:
        interval = FeishuConfig.SYNC_INTERVAL

    logger.info(f"Starting continuous sync with {interval} second interval")

    while True:
        try:
            # Perform incremental sync
            result = sync_data_to_feishu(full_sync=False)

            if result['success']:
                logger.info(f"Sync completed: {result.get('synced_records', 0)} new, "
                           f"{result.get('updated_records', 0)} updated")
            else:
                logger.error(f"Sync failed: {result.get('errors', 'Unknown error')}")

            # Wait for next sync
            logger.info(f"Waiting {interval} seconds until next sync...")
            import time
            time.sleep(interval)

        except KeyboardInterrupt:
            logger.info("Continuous sync stopped by user")
            break
        except Exception as e:
            logger.error(f"Error in continuous sync: {str(e)}")
            # Wait before retry
            import time
            time.sleep(60)


def verify_feishu_connection() -> bool:
    """
    Verify Feishu API connection and credentials

    Returns:
        True if connection successful, False otherwise
    """
    logger.info("Verifying Feishu connection...")

    try:
        client = FeishuClient()
        if client.authenticate():
            logger.success("Successfully connected to Feishu API")
            return True
        else:
            logger.error("Failed to authenticate with Feishu API")
            return False

    except Exception as e:
        logger.error(f"Connection verification failed: {str(e)}")
        return False


def get_sync_status() -> Dict[str, Any]:
    """
    Get current synchronization status

    Returns:
        Status dictionary with sync information
    """
    try:
        storage = LocalStorage()
        feishu_client = FeishuClient()
        data_sync = DataSync(feishu_client, storage)

        stats = data_sync.get_sync_statistics()

        # Format for display
        formatted_status = {
            "Sync Status Counts": stats.get('sync_status_counts', {}),
            "Last Sync Time": stats.get('last_sync_time', 'Never'),
            "Current Table": stats.get('current_table', {}).get('app_token', 'Not created'),
            "Table Created At": stats.get('current_table', {}).get('created_at', 'N/A'),
            "Table History Count": stats.get('table_history_count', 0),
            "Sync State": stats.get('sync_state', {})
        }

        return formatted_status

    except Exception as e:
        logger.error(f"Error getting sync status: {str(e)}")
        return {"error": str(e)}


def main():
    """Main entry point for Feishu sync script"""
    parser = argparse.ArgumentParser(description="Sync WeChat data to Feishu Bitable")

    parser.add_argument(
        "--mode",
        choices=["sync", "continuous", "status", "verify", "retry"],
        default="sync",
        help="Operation mode"
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Perform full sync instead of incremental"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        help="Custom batch size for sync operation"
    )
    parser.add_argument(
        "--interval",
        type=int,
        help="Sync interval in seconds for continuous mode"
    )
    parser.add_argument(
        "--new-table",
        action="store_true",
        help="Create a new Feishu table instead of using existing"
    )
    parser.add_argument(
        "--date-filter",
        type=str,
        help="Date filter (e.g., '2024-09', 'last_30_days', 'last_week')"
    )

    args = parser.parse_args()

    # Setup logging
    setup_logging()

    # Check Feishu credentials
    if not FeishuConfig.APP_ID or not FeishuConfig.APP_SECRET:
        logger.error("Feishu APP_ID and APP_SECRET must be set in environment variables")
        sys.exit(1)

    # Execute based on mode
    if args.mode == "verify":
        # Verify connection
        success = verify_feishu_connection()
        sys.exit(0 if success else 1)

    elif args.mode == "status":
        # Show sync status
        status = get_sync_status()
        logger.info("Current sync status:")
        for key, value in status.items():
            logger.info(f"  {key}: {value}")

    elif args.mode == "retry":
        # Retry failed records
        result = sync_data_to_feishu(retry_failed=True)
        if result['success']:
            logger.success("Retry completed successfully")
        else:
            logger.error(f"Retry failed: {result.get('error')}")
            sys.exit(1)

    elif args.mode == "continuous":
        # Continuous sync mode
        if not FeishuConfig.AUTO_SYNC:
            logger.warning("AUTO_SYNC is disabled in config, but running continuous mode anyway")
        continuous_sync(args.interval)

    else:
        # Single sync operation
        result = sync_data_to_feishu(
            full_sync=args.full,
            batch_size=args.batch_size,
            date_filter=args.date_filter,
            create_new_table=args.new_table
        )

        if result['success']:
            logger.success(
                f"Sync completed successfully: "
                f"{result.get('synced_records', 0)} new, "
                f"{result.get('updated_records', 0)} updated, "
                f"{result.get('failed_records', 0)} failed"
            )
            if result.get('table_url'):
                logger.info(f"View table at: {result['table_url']}")
        else:
            logger.error(f"Sync failed: {result.get('errors')}")
            sys.exit(1)


if __name__ == "__main__":
    main()