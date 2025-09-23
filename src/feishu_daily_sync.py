#!/usr/bin/env python3
"""
微信公众号日度统计数据飞书同步工具
专门处理日度统计维度的数据同步
"""

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Any, Optional
import sqlite3
import logging
from datetime import datetime

# 添加项目根目录到Python路径
sys.path.append(str(Path(__file__).parent.parent))

from src.feishu_client import FeishuClient
from src.utils import setup_logging

class FeishuDailyStatsSync:
    """飞书日度统计数据同步器"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.db_path = Path('data/wechat_analytics.db')
        self.feishu_client = FeishuClient()

    def get_daily_stats_from_db(self, date_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        从数据库获取日度统计数据

        Args:
            date_filter: 日期过滤器，如 'last_30_days' 或 '2025-09'

        Returns:
            日度统计数据列表
        """
        try:
            if not self.db_path.exists():
                self.logger.error("数据库文件不存在，请先导入数据")
                return []

            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row

                # 构建查询条件
                where_clause = ""
                params = []

                if date_filter:
                    if date_filter == 'last_30_days':
                        where_clause = "WHERE date >= date('now', '-30 days')"
                    elif date_filter == 'last_7_days':
                        where_clause = "WHERE date >= date('now', '-7 days')"
                    elif len(date_filter) == 7 and '-' in date_filter:  # YYYY-MM格式
                        where_clause = "WHERE date LIKE ?"
                        params.append(f"{date_filter}%")

                query = f'''
                    SELECT *
                    FROM daily_stats
                    {where_clause}
                    ORDER BY date DESC, channel
                '''

                cursor = conn.execute(query, params)
                rows = cursor.fetchall()

                # 转换为字典列表
                daily_stats = []
                for row in rows:
                    stat = dict(row)
                    daily_stats.append(stat)

                self.logger.info(f"从数据库获取了 {len(daily_stats)} 条日度统计数据")
                return daily_stats

        except Exception as e:
            self.logger.error(f"从数据库获取数据失败: {e}")
            return []

    def prepare_feishu_data(self, daily_stats: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        准备同步到飞书的数据格式

        Args:
            daily_stats: 日度统计数据

        Returns:
            飞书表格格式的数据
        """
        feishu_records = []

        for stat in daily_stats:
            # 转换为飞书表格格式
            # 将日期字符串转换为Unix时间戳（毫秒）
            import datetime
            date_obj = datetime.datetime.strptime(stat['date'], '%Y-%m-%d')
            unix_timestamp = int(date_obj.timestamp() * 1000)

            record = {
                'fields': {
                    '日期': unix_timestamp,
                    '渠道': stat['channel'],
                    '阅读次数': stat['read_count'],
                    '阅读人数': stat['read_users'],
                    '分享次数': stat['share_count'],
                    '分享人数': stat['share_users'],
                    '原文阅读次数': stat['original_read_count'],
                    '原文阅读人数': stat['original_read_users'],
                    '收藏次数': stat['collect_count'],
                    '收藏人数': stat['collect_users'],
                    '群发篇数': stat['post_count'],
                    '人均阅读次数': stat['avg_read_per_user'],
                    '分享率': f"{stat['share_rate']:.2%}",
                    '数据来源': stat['source'],
                    '导入时间': stat['import_time'][:10]  # 只要日期部分
                }
            }

            feishu_records.append(record)

        self.logger.info(f"准备了 {len(feishu_records)} 条飞书同步数据")
        return feishu_records

    def create_feishu_table_schema(self) -> Dict[str, Any]:
        """
        创建飞书表格的字段schema

        Returns:
            飞书表格字段定义
        """
        return {
            'fields': [
                {'field_name': '日期', 'field_type': 1},  # 文本
                {'field_name': '渠道', 'field_type': 1},  # 文本
                {'field_name': '阅读次数', 'field_type': 2},  # 数字
                {'field_name': '阅读人数', 'field_type': 2},  # 数字
                {'field_name': '分享次数', 'field_type': 2},  # 数字
                {'field_name': '分享人数', 'field_type': 2},  # 数字
                {'field_name': '原文阅读次数', 'field_type': 2},  # 数字
                {'field_name': '原文阅读人数', 'field_type': 2},  # 数字
                {'field_name': '收藏次数', 'field_type': 2},  # 数字
                {'field_name': '收藏人数', 'field_type': 2},  # 数字
                {'field_name': '群发篇数', 'field_type': 2},  # 数字
                {'field_name': '人均阅读次数', 'field_type': 2},  # 数字
                {'field_name': '分享率', 'field_type': 1},  # 文本（百分比）
                {'field_name': '数据来源', 'field_type': 1},  # 文本
                {'field_name': '导入时间', 'field_type': 1}   # 文本
            ]
        }

    def sync_to_feishu(self, create_new_table: bool = False, date_filter: Optional[str] = None, table_token: Optional[str] = None) -> Dict[str, Any]:
        """
        同步日度统计数据到飞书

        Args:
            create_new_table: 是否创建新表格
            date_filter: 日期过滤器
            table_token: 现有表格的token（当create_new_table=False时使用）

        Returns:
            同步结果
        """
        try:
            self.logger.info("开始同步日度统计数据到飞书")

            # 获取数据
            daily_stats = self.get_daily_stats_from_db(date_filter)
            if not daily_stats:
                raise ValueError("没有找到需要同步的数据")

            # 验证飞书连接
            if not self.feishu_client.authenticate():
                raise Exception("飞书认证失败")

            # 准备飞书数据
            feishu_records = self.prepare_feishu_data(daily_stats)

            if create_new_table:
                # 创建新表格
                self.logger.info("创建新的飞书多维表格")

                table_name = f"微信公众号日度统计数据_{datetime.now().strftime('%Y%m%d')}"
                schema = self.create_feishu_table_schema()

                table_result = self.feishu_client.create_table(
                    name=table_name,
                    fields=schema['fields']
                )

                if not table_result['success']:
                    raise Exception(f"创建表格失败: {table_result['error']}")

                table_token = table_result['table_token']
                self.logger.info(f"成功创建表格: {table_token}")

            else:
                # 使用现有表格
                if not table_token:
                    raise ValueError("使用现有表格时必须提供table_token参数")
                self.logger.info(f"使用现有表格: {table_token}")

            # 批量添加记录
            sync_result = self.feishu_client.batch_add_records(
                table_token=table_token,
                records=feishu_records
            )

            result = {
                'success': True,
                'table_token': table_token,
                'total_records': len(feishu_records),
                'sync_result': sync_result,
                'date_range': {
                    'min': min(stat['date'] for stat in daily_stats),
                    'max': max(stat['date'] for stat in daily_stats)
                }
            }

            self.logger.info(f"飞书同步完成: {result}")
            return result

        except Exception as e:
            self.logger.error(f"飞书同步失败: {e}")
            return {
                'success': False,
                'error': str(e)
            }

    def get_sync_summary(self) -> Dict[str, Any]:
        """获取同步状态摘要"""
        try:
            daily_stats = self.get_daily_stats_from_db()

            if not daily_stats:
                return {'total_records': 0, 'date_range': {}, 'channels': []}

            # 统计信息
            channels = {}
            for stat in daily_stats:
                channel = stat['channel']
                if channel not in channels:
                    channels[channel] = 0
                channels[channel] += 1

            return {
                'total_records': len(daily_stats),
                'date_range': {
                    'min': min(stat['date'] for stat in daily_stats),
                    'max': max(stat['date'] for stat in daily_stats)
                },
                'channels': list(channels.keys()),
                'total_reads': sum(stat['read_count'] for stat in daily_stats)
            }

        except Exception as e:
            self.logger.error(f"获取同步摘要失败: {e}")
            return {}

def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='微信公众号日度统计数据飞书同步工具')
    parser.add_argument('--new-table', action='store_true', help='创建新的飞书表格')
    parser.add_argument('--table-token', help='现有飞书表格的token（与--new-table互斥）')
    parser.add_argument('--date-filter', help='日期过滤器 (last_30_days, last_7_days, YYYY-MM)')
    parser.add_argument('--status', action='store_true', help='显示同步状态')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       default='INFO', help='日志级别')

    args = parser.parse_args()

    # 参数验证
    if args.new_table and args.table_token:
        print("❌ 错误：--new-table 和 --table-token 不能同时使用")
        sys.exit(1)

    if not args.new_table and not args.table_token and not args.status:
        print("❌ 错误：必须指定 --new-table 或 --table-token（除非使用 --status）")
        sys.exit(1)

    # 设置日志
    setup_logging(log_level=args.log_level)
    logger = logging.getLogger(__name__)

    try:
        print("🚀 微信公众号日度统计数据飞书同步工具")
        print("=" * 60)

        # 创建同步器
        syncer = FeishuDailyStatsSync()

        if args.status:
            # 显示状态
            summary = syncer.get_sync_summary()
            print("📊 当前数据状态:")
            print(f"  - 总记录数: {summary['total_records']}")
            if summary['date_range']:
                print(f"  - 日期范围: {summary['date_range']['min']} 到 {summary['date_range']['max']}")
            print(f"  - 渠道数量: {len(summary['channels'])}")
            print(f"  - 总阅读量: {summary.get('total_reads', 0)}")
            return

        # 执行同步
        result = syncer.sync_to_feishu(
            create_new_table=args.new_table,
            date_filter=args.date_filter,
            table_token=args.table_token
        )

        if result['success']:
            print("✅ 同步成功!")
            print(f"📋 表格Token: {result['table_token']}")
            print(f"📊 同步记录数: {result['total_records']}")
            print(f"📅 数据范围: {result['date_range']['min']} 到 {result['date_range']['max']}")
            print()
            print("🔗 访问飞书查看数据:")
            print(f"https://bytedance.feishu.cn/base/{result['table_token']}")
        else:
            print(f"❌ 同步失败: {result['error']}")

    except Exception as e:
        logger.error(f"同步失败: {e}")
        print(f"❌ 同步失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()