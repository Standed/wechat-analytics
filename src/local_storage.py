"""
Local storage management for WeChat Official Account data
Handles SQLite database operations, CSV export, and data deduplication
"""
import sqlite3
import pandas as pd
import json
from typing import Dict, List, Optional, Any, Union
from datetime import datetime, timedelta
from pathlib import Path
import hashlib
import csv

from loguru import logger
from config.settings import DataConfig
from src.utils import get_timestamp, load_data_from_json


class LocalStorage:
    """
    Local storage manager for WeChat Official Account analytics data

    Features:
    - SQLite database management with proper schema
    - Data deduplication and conflict resolution
    - CSV/Excel export functionality
    - Monthly data organization
    - Data integrity validation
    """

    def __init__(self, db_path: Optional[Path] = None):
        """
        Initialize LocalStorage with database path

        Args:
            db_path: Path to SQLite database file. Defaults to data/wechat_analytics.db
        """
        self.db_path = db_path or (DataConfig.DATA_DIR / "wechat_analytics.db")
        self.db_path.parent.mkdir(exist_ok=True)
        self._init_database()

    def _init_database(self) -> None:
        """Initialize database with required tables and indexes"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                # Enable foreign keys
                conn.execute("PRAGMA foreign_keys = ON")

                # Create articles table with comprehensive schema
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS articles (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,

                        -- Basic article information
                        article_id TEXT UNIQUE,
                        title TEXT NOT NULL,
                        article_url TEXT,
                        publish_date TEXT,

                        -- Basic engagement metrics
                        read_count INTEGER DEFAULT 0,
                        like_count INTEGER DEFAULT 0,
                        share_count INTEGER DEFAULT 0,
                        comment_count INTEGER DEFAULT 0,
                        collect_count INTEGER DEFAULT 0,

                        -- Advanced performance metrics
                        avg_read_time REAL DEFAULT 0.0,
                        completion_rate REAL DEFAULT 0.0,
                        delivery_rate REAL DEFAULT 0.0,
                        bounce_rate REAL DEFAULT 0.0,

                        -- Sharing and viral metrics
                        first_share_count INTEGER DEFAULT 0,
                        first_share_rate REAL DEFAULT 0.0,
                        next_day_share_ratio REAL DEFAULT 0.0,
                        next_day_share_count INTEGER DEFAULT 0,
                        next_day_like_count INTEGER DEFAULT 0,
                        viral_coefficient REAL DEFAULT 0.0,

                        -- Time-based metrics (stored as JSON)
                        read_time_distribution TEXT,
                        peak_read_hour INTEGER DEFAULT 0,
                        engagement_decay_rate REAL DEFAULT 0.0,

                        -- Metadata
                        extraction_time TEXT NOT NULL,
                        validation_time TEXT,
                        cleaning_time TEXT,
                        data_source TEXT DEFAULT 'wechat_mp_backend',
                        extractor_version TEXT DEFAULT '2.0.0',
                        is_validated BOOLEAN DEFAULT FALSE,
                        is_cleaned BOOLEAN DEFAULT FALSE,

                        -- Data integrity
                        data_hash TEXT,
                        last_updated TEXT DEFAULT CURRENT_TIMESTAMP,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Create account information table
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS account_info (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        nickname TEXT,
                        login_time TEXT,
                        login_url TEXT,
                        is_authenticated BOOLEAN DEFAULT FALSE,
                        session_data TEXT,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Create extraction logs table
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS extraction_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        extraction_time TEXT NOT NULL,
                        total_articles_found INTEGER DEFAULT 0,
                        articles_extracted INTEGER DEFAULT 0,
                        successful_extractions INTEGER DEFAULT 0,
                        failed_extractions INTEGER DEFAULT 0,
                        extraction_success_rate TEXT,
                        account_nickname TEXT,
                        date_range_days INTEGER DEFAULT 30,
                        errors TEXT,
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP
                    )
                """)

                # Create indexes for better performance
                indexes = [
                    "CREATE INDEX IF NOT EXISTS idx_articles_id ON articles(article_id)",
                    "CREATE INDEX IF NOT EXISTS idx_articles_title ON articles(title)",
                    "CREATE INDEX IF NOT EXISTS idx_articles_date ON articles(publish_date)",
                    "CREATE INDEX IF NOT EXISTS idx_articles_extraction ON articles(extraction_time)",
                    "CREATE INDEX IF NOT EXISTS idx_articles_read_count ON articles(read_count)",
                    "CREATE INDEX IF NOT EXISTS idx_articles_hash ON articles(data_hash)",
                    "CREATE INDEX IF NOT EXISTS idx_extraction_logs_time ON extraction_logs(extraction_time)"
                ]

                for index_sql in indexes:
                    conn.execute(index_sql)

                conn.commit()
                logger.info(f"Database initialized at {self.db_path}")

        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            raise

    def save_to_sqlite(self, articles_data: List[Dict[str, Any]], account_info: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Save articles data to SQLite database with deduplication

        Args:
            articles_data: List of article data dictionaries
            account_info: Optional account information

        Returns:
            Dictionary with save operation results
        """
        if not articles_data:
            logger.warning("No articles data to save")
            return {"success": False, "message": "No data provided"}

        try:
            results = {
                "success": False,
                "total_articles": len(articles_data),
                "new_articles": 0,
                "updated_articles": 0,
                "duplicates_skipped": 0,
                "errors": []
            }

            with sqlite3.connect(self.db_path) as conn:
                # Save account info if provided
                if account_info:
                    self._save_account_info(conn, account_info)

                # Process each article
                for article in articles_data:
                    try:
                        result = self._save_single_article(conn, article)
                        if result == "new":
                            results["new_articles"] += 1
                        elif result == "updated":
                            results["updated_articles"] += 1
                        elif result == "duplicate":
                            results["duplicates_skipped"] += 1

                    except Exception as e:
                        error_msg = f"Failed to save article '{article.get('title', 'Unknown')}': {e}"
                        logger.error(error_msg)
                        results["errors"].append(error_msg)

                # Log extraction summary
                self._log_extraction_summary(conn, results, account_info)

                conn.commit()
                results["success"] = True

                logger.info(f"Saved to database: {results['new_articles']} new, "
                           f"{results['updated_articles']} updated, "
                           f"{results['duplicates_skipped']} duplicates skipped")

        except Exception as e:
            logger.error(f"Failed to save data to SQLite: {e}")
            results["errors"].append(str(e))

        return results

    def _save_single_article(self, conn: sqlite3.Connection, article: Dict[str, Any]) -> str:
        """
        Save a single article with duplicate detection

        Returns:
            "new", "updated", or "duplicate"
        """
        # Generate data hash for duplicate detection
        data_hash = self._generate_data_hash(article)
        article_id = article.get('article_id')

        # Check for existing article
        existing = None
        if article_id:
            cursor = conn.execute(
                "SELECT id, data_hash, last_updated FROM articles WHERE article_id = ?",
                (article_id,)
            )
            existing = cursor.fetchone()

        # If no article_id, try to find by title and date
        if not existing:
            title = article.get('title', '')
            publish_date = article.get('publish_date', '')
            if title and publish_date:
                cursor = conn.execute(
                    "SELECT id, data_hash, last_updated FROM articles WHERE title = ? AND publish_date = ?",
                    (title, publish_date)
                )
                existing = cursor.fetchone()

        # Determine action based on existing data
        if existing:
            existing_id, existing_hash, last_updated = existing

            # If data is identical, skip
            if existing_hash == data_hash:
                return "duplicate"

            # Update existing record with new data
            self._update_article(conn, existing_id, article, data_hash)
            return "updated"
        else:
            # Insert new article
            self._insert_article(conn, article, data_hash)
            return "new"

    def _insert_article(self, conn: sqlite3.Connection, article: Dict[str, Any], data_hash: str) -> None:
        """Insert new article into database"""
        # Convert complex data to JSON strings
        read_time_dist = json.dumps(article.get('read_time_distribution', {}))

        insert_sql = """
            INSERT INTO articles (
                article_id, title, article_url, publish_date,
                read_count, like_count, share_count, comment_count, collect_count,
                avg_read_time, completion_rate, delivery_rate, bounce_rate,
                first_share_count, first_share_rate, next_day_share_ratio,
                next_day_share_count, next_day_like_count, viral_coefficient,
                read_time_distribution, peak_read_hour, engagement_decay_rate,
                extraction_time, validation_time, cleaning_time,
                data_source, extractor_version, is_validated, is_cleaned,
                data_hash, last_updated
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """

        values = (
            article.get('article_id'),
            article.get('title'),
            article.get('article_url'),
            article.get('publish_date'),
            article.get('read_count', 0),
            article.get('like_count', 0),
            article.get('share_count', 0),
            article.get('comment_count', 0),
            article.get('collect_count', 0),
            article.get('avg_read_time', 0.0),
            article.get('completion_rate', 0.0),
            article.get('delivery_rate', 0.0),
            article.get('bounce_rate', 0.0),
            article.get('first_share_count', 0),
            article.get('first_share_rate', 0.0),
            article.get('next_day_share_ratio', 0.0),
            article.get('next_day_share_count', 0),
            article.get('next_day_like_count', 0),
            article.get('viral_coefficient', 0.0),
            read_time_dist,
            article.get('peak_read_hour', 0),
            article.get('engagement_decay_rate', 0.0),
            article.get('extraction_time'),
            article.get('validation_time'),
            article.get('cleaning_time'),
            article.get('data_source', 'wechat_mp_backend'),
            article.get('extractor_version', '2.0.0'),
            article.get('is_validated', False),
            article.get('is_cleaned', False),
            data_hash,
            get_timestamp()
        )

        conn.execute(insert_sql, values)

    def _update_article(self, conn: sqlite3.Connection, article_id: int, article: Dict[str, Any], data_hash: str) -> None:
        """Update existing article with new data"""
        read_time_dist = json.dumps(article.get('read_time_distribution', {}))

        update_sql = """
            UPDATE articles SET
                title = ?, article_url = ?, publish_date = ?,
                read_count = ?, like_count = ?, share_count = ?, comment_count = ?, collect_count = ?,
                avg_read_time = ?, completion_rate = ?, delivery_rate = ?, bounce_rate = ?,
                first_share_count = ?, first_share_rate = ?, next_day_share_ratio = ?,
                next_day_share_count = ?, next_day_like_count = ?, viral_coefficient = ?,
                read_time_distribution = ?, peak_read_hour = ?, engagement_decay_rate = ?,
                extraction_time = ?, validation_time = ?, cleaning_time = ?,
                data_source = ?, extractor_version = ?, is_validated = ?, is_cleaned = ?,
                data_hash = ?, last_updated = ?
            WHERE id = ?
        """

        values = (
            article.get('title'),
            article.get('article_url'),
            article.get('publish_date'),
            article.get('read_count', 0),
            article.get('like_count', 0),
            article.get('share_count', 0),
            article.get('comment_count', 0),
            article.get('collect_count', 0),
            article.get('avg_read_time', 0.0),
            article.get('completion_rate', 0.0),
            article.get('delivery_rate', 0.0),
            article.get('bounce_rate', 0.0),
            article.get('first_share_count', 0),
            article.get('first_share_rate', 0.0),
            article.get('next_day_share_ratio', 0.0),
            article.get('next_day_share_count', 0),
            article.get('next_day_like_count', 0),
            article.get('viral_coefficient', 0.0),
            read_time_dist,
            article.get('peak_read_hour', 0),
            article.get('engagement_decay_rate', 0.0),
            article.get('extraction_time'),
            article.get('validation_time'),
            article.get('cleaning_time'),
            article.get('data_source', 'wechat_mp_backend'),
            article.get('extractor_version', '2.0.0'),
            article.get('is_validated', False),
            article.get('is_cleaned', False),
            data_hash,
            get_timestamp(),
            article_id
        )

        conn.execute(update_sql, values)

    def _save_account_info(self, conn: sqlite3.Connection, account_info: Dict[str, Any]) -> None:
        """Save account information"""
        try:
            # Check if account info already exists
            cursor = conn.execute("SELECT id FROM account_info ORDER BY created_at DESC LIMIT 1")
            existing = cursor.fetchone()

            if existing:
                # Update existing record
                conn.execute("""
                    UPDATE account_info SET
                        nickname = ?, login_time = ?, login_url = ?,
                        is_authenticated = ?, session_data = ?, updated_at = ?
                    WHERE id = ?
                """, (
                    account_info.get('nickname'),
                    account_info.get('login_time'),
                    account_info.get('login_url'),
                    account_info.get('is_authenticated', False),
                    json.dumps(account_info),
                    get_timestamp(),
                    existing[0]
                ))
            else:
                # Insert new record
                conn.execute("""
                    INSERT INTO account_info (
                        nickname, login_time, login_url, is_authenticated, session_data
                    ) VALUES (?, ?, ?, ?, ?)
                """, (
                    account_info.get('nickname'),
                    account_info.get('login_time'),
                    account_info.get('login_url'),
                    account_info.get('is_authenticated', False),
                    json.dumps(account_info)
                ))

        except Exception as e:
            logger.warning(f"Failed to save account info: {e}")

    def _log_extraction_summary(self, conn: sqlite3.Connection, results: Dict[str, Any], account_info: Optional[Dict] = None) -> None:
        """Log extraction summary to database"""
        try:
            conn.execute("""
                INSERT INTO extraction_logs (
                    extraction_time, total_articles_found, articles_extracted,
                    successful_extractions, failed_extractions, extraction_success_rate,
                    account_nickname, errors
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                get_timestamp(),
                results.get('total_articles', 0),
                results.get('new_articles', 0) + results.get('updated_articles', 0),
                results.get('new_articles', 0) + results.get('updated_articles', 0),
                len(results.get('errors', [])),
                f"{((results.get('new_articles', 0) + results.get('updated_articles', 0)) / max(1, results.get('total_articles', 1)) * 100):.1f}%",
                account_info.get('nickname') if account_info else None,
                json.dumps(results.get('errors', []))
            ))
        except Exception as e:
            logger.warning(f"Failed to log extraction summary: {e}")

    def export_to_csv(self, output_path: Optional[Path] = None, date_filter: Optional[str] = None) -> Path:
        """
        Export articles data to CSV file

        Args:
            output_path: Output file path. If None, generates timestamped filename
            date_filter: Optional date filter (e.g., '2024-09', 'last_30_days', 'last_week')

        Returns:
            Path to exported CSV file
        """
        if not output_path:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filter_suffix = f"_{date_filter}" if date_filter else ""
            output_path = DataConfig.DATA_DIR / f"wechat_articles{filter_suffix}_{timestamp}.csv"

        try:
            # Build query with optional date filter
            query = "SELECT * FROM articles"
            params = []

            if date_filter:
                if date_filter == 'last_30_days':
                    cutoff_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
                    query += " WHERE publish_date >= ?"
                    params.append(cutoff_date)
                elif date_filter == 'last_week':
                    cutoff_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
                    query += " WHERE publish_date >= ?"
                    params.append(cutoff_date)
                elif len(date_filter) == 7 and '-' in date_filter:  # Format: YYYY-MM
                    query += " WHERE publish_date LIKE ?"
                    params.append(f"{date_filter}%")

            query += " ORDER BY publish_date DESC, extraction_time DESC"

            # Execute query and export to CSV
            with sqlite3.connect(self.db_path) as conn:
                df = pd.read_sql_query(query, conn, params=params)

                # Process JSON fields for CSV export
                if 'read_time_distribution' in df.columns:
                    df['read_time_distribution'] = df['read_time_distribution'].apply(
                        lambda x: str(x) if x else ''
                    )

                # Export to CSV
                df.to_csv(output_path, index=False, encoding='utf-8-sig')

                logger.info(f"Exported {len(df)} articles to {output_path}")

        except Exception as e:
            logger.error(f"Failed to export to CSV: {e}")
            raise

        return output_path

    def export_to_excel(self, output_path: Optional[Path] = None, date_filter: Optional[str] = None) -> Path:
        """
        Export articles data to Excel file with multiple sheets

        Args:
            output_path: Output file path
            date_filter: Optional date filter

        Returns:
            Path to exported Excel file
        """
        if not output_path:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filter_suffix = f"_{date_filter}" if date_filter else ""
            output_path = DataConfig.DATA_DIR / f"wechat_analytics{filter_suffix}_{timestamp}.xlsx"

        try:
            with sqlite3.connect(self.db_path) as conn:
                # Build date filter
                date_condition = ""
                params = []
                if date_filter:
                    if date_filter == 'last_30_days':
                        cutoff_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
                        date_condition = " WHERE publish_date >= ?"
                        params.append(cutoff_date)
                    elif date_filter == 'last_week':
                        cutoff_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
                        date_condition = " WHERE publish_date >= ?"
                        params.append(cutoff_date)
                    elif len(date_filter) == 7 and '-' in date_filter:
                        date_condition = " WHERE publish_date LIKE ?"
                        params.append(f"{date_filter}%")

                with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
                    # Main articles data
                    articles_query = f"SELECT * FROM articles{date_condition} ORDER BY publish_date DESC"
                    articles_df = pd.read_sql_query(articles_query, conn, params=params)
                    articles_df.to_excel(writer, sheet_name='Articles', index=False)

                    # Summary statistics
                    summary_query = f"""
                        SELECT
                            COUNT(*) as total_articles,
                            SUM(read_count) as total_reads,
                            SUM(like_count) as total_likes,
                            SUM(share_count) as total_shares,
                            AVG(read_count) as avg_reads,
                            AVG(completion_rate) as avg_completion_rate,
                            MAX(read_count) as max_reads,
                            MIN(read_count) as min_reads
                        FROM articles{date_condition}
                    """
                    summary_df = pd.read_sql_query(summary_query, conn, params=params)
                    summary_df.to_excel(writer, sheet_name='Summary', index=False)

                    # Monthly breakdown
                    monthly_query = f"""
                        SELECT
                            substr(publish_date, 1, 7) as month,
                            COUNT(*) as articles_count,
                            SUM(read_count) as total_reads,
                            AVG(read_count) as avg_reads,
                            SUM(like_count) as total_likes,
                            SUM(share_count) as total_shares
                        FROM articles{date_condition}
                        GROUP BY substr(publish_date, 1, 7)
                        ORDER BY month DESC
                    """
                    monthly_df = pd.read_sql_query(monthly_query, conn, params=params)
                    monthly_df.to_excel(writer, sheet_name='Monthly Stats', index=False)

                    # Extraction logs
                    logs_df = pd.read_sql_query("SELECT * FROM extraction_logs ORDER BY extraction_time DESC LIMIT 100", conn)
                    logs_df.to_excel(writer, sheet_name='Extraction Logs', index=False)

                logger.info(f"Exported analytics to Excel: {output_path}")

        except Exception as e:
            logger.error(f"Failed to export to Excel: {e}")
            raise

        return output_path

    def handle_duplicates(self, strategy: str = "update") -> Dict[str, Any]:
        """
        Handle duplicate articles in database

        Args:
            strategy: "update", "delete", or "merge"

        Returns:
            Dictionary with operation results
        """
        results = {
            "duplicates_found": 0,
            "duplicates_processed": 0,
            "strategy_used": strategy,
            "errors": []
        }

        try:
            with sqlite3.connect(self.db_path) as conn:
                # Find duplicates based on title and publish_date
                duplicates_query = """
                    SELECT title, publish_date, COUNT(*) as count, GROUP_CONCAT(id) as ids
                    FROM articles
                    GROUP BY title, publish_date
                    HAVING count > 1
                """

                cursor = conn.execute(duplicates_query)
                duplicates = cursor.fetchall()
                results["duplicates_found"] = len(duplicates)

                for title, publish_date, count, ids_str in duplicates:
                    try:
                        ids = [int(id_) for id_ in ids_str.split(',')]

                        if strategy == "delete":
                            # Keep the latest record, delete others
                            ids_to_delete = ids[:-1]
                            placeholders = ','.join(['?'] * len(ids_to_delete))
                            conn.execute(f"DELETE FROM articles WHERE id IN ({placeholders})", ids_to_delete)

                        elif strategy == "update":
                            # Merge data into the latest record
                            latest_id = max(ids)
                            older_ids = [id_ for id_ in ids if id_ != latest_id]

                            # Get latest record data
                            latest_data = conn.execute("SELECT * FROM articles WHERE id = ?", (latest_id,)).fetchone()

                            # Update metrics with max values from duplicates
                            update_query = """
                                UPDATE articles SET
                                    read_count = (SELECT MAX(read_count) FROM articles WHERE id IN ({placeholders})),
                                    like_count = (SELECT MAX(like_count) FROM articles WHERE id IN ({placeholders})),
                                    share_count = (SELECT MAX(share_count) FROM articles WHERE id IN ({placeholders})),
                                    last_updated = ?
                                WHERE id = ?
                            """.format(placeholders=','.join(['?'] * len(ids)))

                            conn.execute(update_query, ids + [get_timestamp(), latest_id])

                            # Delete older records
                            if older_ids:
                                placeholders = ','.join(['?'] * len(older_ids))
                                conn.execute(f"DELETE FROM articles WHERE id IN ({placeholders})", older_ids)

                        results["duplicates_processed"] += 1

                    except Exception as e:
                        error_msg = f"Failed to process duplicate '{title}': {e}"
                        logger.error(error_msg)
                        results["errors"].append(error_msg)

                conn.commit()
                logger.info(f"Processed {results['duplicates_processed']} duplicates using '{strategy}' strategy")

        except Exception as e:
            error_msg = f"Duplicate handling failed: {e}"
            logger.error(error_msg)
            results["errors"].append(error_msg)

        return results

    def _generate_data_hash(self, article: Dict[str, Any]) -> str:
        """Generate hash for article data to detect changes"""
        # Select key fields for hash generation
        key_fields = [
            'title', 'publish_date', 'read_count', 'like_count', 'share_count',
            'completion_rate', 'delivery_rate', 'first_share_count'
        ]

        hash_data = []
        for field in key_fields:
            value = article.get(field, '')
            hash_data.append(f"{field}:{value}")

        hash_string = '|'.join(hash_data)
        return hashlib.md5(hash_string.encode()).hexdigest()

    def get_statistics(self, date_filter: Optional[str] = None) -> Dict[str, Any]:
        """
        Get database statistics

        Args:
            date_filter: Optional date filter

        Returns:
            Dictionary with statistics
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                # Build date condition
                date_condition = ""
                params = []
                if date_filter:
                    if date_filter == 'last_30_days':
                        cutoff_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
                        date_condition = " WHERE publish_date >= ?"
                        params.append(cutoff_date)
                    elif len(date_filter) == 7 and '-' in date_filter:
                        date_condition = " WHERE publish_date LIKE ?"
                        params.append(f"{date_filter}%")

                # Basic statistics
                stats_query = f"""
                    SELECT
                        COUNT(*) as total_articles,
                        SUM(read_count) as total_reads,
                        SUM(like_count) as total_likes,
                        SUM(share_count) as total_shares,
                        AVG(read_count) as avg_reads,
                        AVG(completion_rate) as avg_completion_rate,
                        MAX(read_count) as max_reads,
                        MIN(publish_date) as earliest_article,
                        MAX(publish_date) as latest_article
                    FROM articles{date_condition}
                """

                cursor = conn.execute(stats_query, params)
                stats = cursor.fetchone()

                # Get latest extraction info
                cursor = conn.execute("SELECT * FROM extraction_logs ORDER BY extraction_time DESC LIMIT 1")
                latest_extraction = cursor.fetchone()

                return {
                    "total_articles": stats[0] or 0,
                    "total_reads": stats[1] or 0,
                    "total_likes": stats[2] or 0,
                    "total_shares": stats[3] or 0,
                    "avg_reads": round(stats[4] or 0, 2),
                    "avg_completion_rate": round(stats[5] or 0, 2),
                    "max_reads": stats[6] or 0,
                    "date_range": f"{stats[7]} to {stats[8]}" if stats[7] and stats[8] else "No data",
                    "latest_extraction": latest_extraction[1] if latest_extraction else "None",
                    "database_size": f"{self.db_path.stat().st_size / 1024:.1f} KB" if self.db_path.exists() else "0 KB"
                }

        except Exception as e:
            logger.error(f"Failed to get statistics: {e}")
            return {"error": str(e)}