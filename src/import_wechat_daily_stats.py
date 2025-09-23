#!/usr/bin/env python3
"""
微信公众号日度统计数据导入工具
专门处理按日期和渠道维度的统计数据
"""

import pandas as pd
import argparse
import sys
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import logging
import sqlite3

# 添加项目根目录到Python路径
sys.path.append(str(Path(__file__).parent.parent))

from src.utils import setup_logging

class WeChatDailyStatsImporter:
    """微信日度统计数据导入器"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.db_path = Path('data/wechat_analytics.db')
        self.db_path.parent.mkdir(exist_ok=True)

    def parse_excel(self, file_path: str) -> List[Dict[str, Any]]:
        """
        解析微信导出的日度统计Excel文件

        Args:
            file_path: Excel文件路径

        Returns:
            标准化的日度统计数据列表
        """
        try:
            self.logger.info(f"开始解析Excel文件: {file_path}")

            # 读取Excel文件
            df = pd.read_excel(file_path)
            self.logger.info(f"读取到 {len(df)} 行数据")

            # 显示列名
            self.logger.info(f"数据列名: {list(df.columns)}")

            # 转换为标准格式
            daily_stats = []
            for index, row in df.iterrows():
                stat = self._normalize_row(row, index)
                if stat:
                    daily_stats.append(stat)

            self.logger.info(f"成功解析 {len(daily_stats)} 条日度统计")
            return daily_stats

        except Exception as e:
            self.logger.error(f"解析Excel文件失败: {e}")
            raise

    def _normalize_row(self, row: pd.Series, index: int) -> Optional[Dict[str, Any]]:
        """
        标准化单行数据

        Args:
            row: pandas行数据
            index: 行索引

        Returns:
            标准化的日度统计数据字典
        """
        try:
            # 标准化字段映射
            stat = {
                'date': self._parse_date(row.get('日期')),
                'read_count': int(row.get('阅读次数', 0)),
                'read_users': int(row.get('阅读人数', 0)),
                'share_count': int(row.get('分享次数', 0)),
                'share_users': int(row.get('分享人数', 0)),
                'original_read_count': int(row.get('阅读原文次数', 0)),
                'original_read_users': int(row.get('阅读原文人数', 0)),
                'collect_count': int(row.get('收藏次数', 0)),
                'collect_users': int(row.get('收藏人数', 0)),
                'post_count': int(row.get('群发篇数', 0)),
                'channel': str(row.get('渠道', '未知')),

                # 添加导入信息
                'source': 'excel_daily_import',
                'import_time': datetime.now().isoformat(),
                'excel_row': index + 1
            }

            # 计算衍生指标
            if stat['read_users'] > 0:
                stat['avg_read_per_user'] = round(stat['read_count'] / stat['read_users'], 2)
                stat['share_rate'] = round(stat['share_users'] / stat['read_users'], 4)
            else:
                stat['avg_read_per_user'] = 0
                stat['share_rate'] = 0

            return stat

        except Exception as e:
            self.logger.error(f"处理第{index+1}行数据失败: {e}")
            return None

    def _parse_date(self, date_value) -> str:
        """解析日期"""
        try:
            if isinstance(date_value, (int, float)):
                # 处理 20250921 这种格式
                date_str = str(int(date_value))
                if len(date_str) == 8:
                    year = date_str[:4]
                    month = date_str[4:6]
                    day = date_str[6:8]
                    return f"{year}-{month}-{day}"

            elif isinstance(date_value, str):
                # 尝试多种日期格式
                for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y%m%d']:
                    try:
                        dt = datetime.strptime(date_value, fmt)
                        return dt.strftime('%Y-%m-%d')
                    except ValueError:
                        continue

            elif hasattr(date_value, 'strftime'):
                return date_value.strftime('%Y-%m-%d')

            return str(date_value)[:10]

        except Exception:
            return datetime.now().strftime('%Y-%m-%d')

    def create_database_table(self):
        """创建日度统计数据表"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS daily_stats (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        date TEXT NOT NULL,
                        channel TEXT NOT NULL,
                        read_count INTEGER DEFAULT 0,
                        read_users INTEGER DEFAULT 0,
                        share_count INTEGER DEFAULT 0,
                        share_users INTEGER DEFAULT 0,
                        original_read_count INTEGER DEFAULT 0,
                        original_read_users INTEGER DEFAULT 0,
                        collect_count INTEGER DEFAULT 0,
                        collect_users INTEGER DEFAULT 0,
                        post_count INTEGER DEFAULT 0,
                        avg_read_per_user REAL DEFAULT 0,
                        share_rate REAL DEFAULT 0,
                        source TEXT,
                        import_time TEXT,
                        excel_row INTEGER,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(date, channel)
                    )
                ''')

                # 创建索引
                conn.execute('CREATE INDEX IF NOT EXISTS idx_daily_stats_date ON daily_stats(date)')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_daily_stats_channel ON daily_stats(channel)')

                self.logger.info("日度统计数据表创建成功")

        except Exception as e:
            self.logger.error(f"创建数据库表失败: {e}")
            raise

    def save_to_database(self, daily_stats: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        保存数据到数据库

        Args:
            daily_stats: 日度统计数据列表

        Returns:
            保存结果统计
        """
        try:
            self.logger.info(f"开始保存 {len(daily_stats)} 条日度统计到数据库")

            # 确保表存在
            self.create_database_table()

            inserted = 0
            updated = 0
            errors = 0

            with sqlite3.connect(self.db_path) as conn:
                for stat in daily_stats:
                    try:
                        # 检查是否已存在
                        cursor = conn.execute(
                            'SELECT id FROM daily_stats WHERE date = ? AND channel = ?',
                            (stat['date'], stat['channel'])
                        )
                        existing = cursor.fetchone()

                        if existing:
                            # 更新现有记录
                            conn.execute('''
                                UPDATE daily_stats SET
                                    read_count = ?, read_users = ?, share_count = ?, share_users = ?,
                                    original_read_count = ?, original_read_users = ?, collect_count = ?, collect_users = ?,
                                    post_count = ?, avg_read_per_user = ?, share_rate = ?,
                                    source = ?, import_time = ?, excel_row = ?
                                WHERE date = ? AND channel = ?
                            ''', (
                                stat['read_count'], stat['read_users'], stat['share_count'], stat['share_users'],
                                stat['original_read_count'], stat['original_read_users'],
                                stat['collect_count'], stat['collect_users'],
                                stat['post_count'], stat['avg_read_per_user'], stat['share_rate'],
                                stat['source'], stat['import_time'], stat['excel_row'],
                                stat['date'], stat['channel']
                            ))
                            updated += 1
                        else:
                            # 插入新记录
                            conn.execute('''
                                INSERT INTO daily_stats (
                                    date, channel, read_count, read_users, share_count, share_users,
                                    original_read_count, original_read_users, collect_count, collect_users,
                                    post_count, avg_read_per_user, share_rate,
                                    source, import_time, excel_row
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ''', (
                                stat['date'], stat['channel'], stat['read_count'], stat['read_users'],
                                stat['share_count'], stat['share_users'], stat['original_read_count'], stat['original_read_users'],
                                stat['collect_count'], stat['collect_users'], stat['post_count'],
                                stat['avg_read_per_user'], stat['share_rate'],
                                stat['source'], stat['import_time'], stat['excel_row']
                            ))
                            inserted += 1

                    except Exception as e:
                        self.logger.error(f"保存单条记录失败: {e}")
                        errors += 1

            result = {
                'total_processed': len(daily_stats),
                'inserted': inserted,
                'updated': updated,
                'errors': errors,
                'success': errors == 0
            }

            self.logger.info(f"数据保存完成: {result}")
            return result

        except Exception as e:
            self.logger.error(f"保存数据失败: {e}")
            raise

    def get_summary_stats(self) -> Dict[str, Any]:
        """获取数据库统计信息"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                # 总记录数
                total_count = conn.execute('SELECT COUNT(*) FROM daily_stats').fetchone()[0]

                # 日期范围
                date_range = conn.execute('''
                    SELECT MIN(date) as min_date, MAX(date) as max_date
                    FROM daily_stats
                ''').fetchone()

                # 渠道分布
                channels = conn.execute('''
                    SELECT channel, COUNT(*) as count
                    FROM daily_stats
                    GROUP BY channel
                    ORDER BY count DESC
                ''').fetchall()

                # 总阅读量
                total_reads = conn.execute('SELECT SUM(read_count) FROM daily_stats').fetchone()[0] or 0

                return {
                    'total_records': total_count,
                    'date_range': {'min': date_range[0], 'max': date_range[1]} if date_range[0] else {},
                    'channels': [{'name': ch[0], 'count': ch[1]} for ch in channels],
                    'total_reads': total_reads
                }

        except Exception as e:
            self.logger.error(f"获取统计信息失败: {e}")
            return {}

    def process_file(self, file_path: str) -> Dict[str, Any]:
        """
        处理整个Excel文件

        Args:
            file_path: Excel文件路径

        Returns:
            处理结果
        """
        # 检查文件是否存在
        if not Path(file_path).exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        # 解析Excel
        daily_stats = self.parse_excel(file_path)

        if not daily_stats:
            raise ValueError("未能从Excel文件中解析到任何数据")

        # 保存到数据库
        result = self.save_to_database(daily_stats)

        # 获取数据库统计
        db_stats = self.get_summary_stats()

        return {
            'file_path': file_path,
            'total_records': len(daily_stats),
            'save_result': result,
            'database_stats': db_stats,
            'success': True
        }

def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='微信公众号日度统计数据导入工具')
    parser.add_argument('--file', '-f', required=True, help='微信导出的Excel文件路径')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       default='INFO', help='日志级别')

    args = parser.parse_args()

    # 设置日志
    setup_logging(log_level=args.log_level)
    logger = logging.getLogger(__name__)

    try:
        print("🚀 微信公众号日度统计数据导入工具")
        print("=" * 50)

        # 创建导入器
        importer = WeChatDailyStatsImporter()

        # 处理文件
        result = importer.process_file(args.file)

        print(f"✅ 导入成功!")
        print(f"📁 文件: {result['file_path']}")
        print(f"📊 处理记录数: {result['total_records']}")
        print(f"💾 保存结果: 新增{result['save_result']['inserted']}, 更新{result['save_result']['updated']}")

        db_stats = result['database_stats']
        print(f"📈 数据库统计:")
        print(f"  - 总记录数: {db_stats['total_records']}")
        print(f"  - 日期范围: {db_stats['date_range']['min']} 到 {db_stats['date_range']['max']}")
        print(f"  - 总阅读量: {db_stats['total_reads']}")
        channels_str = ', '.join([f"{ch['name']}({ch['count']})" for ch in db_stats['channels']])
        print(f"  - 渠道分布: {channels_str}")

        print()
        print("🔄 下一步操作:")
        print("1. 同步到飞书: python src/main_feishu_sync.py --new-table --full")
        print("2. 查看数据: sqlite3 data/wechat_analytics.db")

    except Exception as e:
        logger.error(f"导入失败: {e}")
        print(f"❌ 导入失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()