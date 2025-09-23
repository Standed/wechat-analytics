#!/usr/bin/env python3
"""
多账号运营分析工具
基于卡兹克的数据分析策略，专门用于AI视频号群的运营分析
"""

import sqlite3
import argparse
import sys
from pathlib import Path
from typing import Dict, List, Any, Optional
import logging
from datetime import datetime

# 添加项目根目录到Python路径
sys.path.append(str(Path(__file__).parent.parent))

from src.utils import setup_logging

class MultiAccountAnalyzer:
    """多账号运营分析器"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.db_path = Path('data/wechat_analytics.db')

    def get_account_list(self) -> List[str]:
        """获取所有账号列表"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute('''
                    SELECT DISTINCT account_name
                    FROM article_operations
                    WHERE account_name IS NOT NULL
                    ORDER BY account_name
                ''')
                accounts = [row[0] for row in cursor.fetchall()]
                return accounts
        except Exception as e:
            self.logger.error(f"获取账号列表失败: {e}")
            return []

    def get_account_stats(self, account_name: str = None) -> Dict[str, Any]:
        """
        获取账号统计数据

        Args:
            account_name: 账号名称，None表示获取全部

        Returns:
            账号统计数据
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                # 构建查询条件
                where_clause = ""
                params = []
                if account_name:
                    where_clause = "WHERE account_name = ?"
                    params.append(account_name)

                # 核心指标统计 - 仅使用实际存在的16个字段
                query = f'''
                    SELECT
                        COUNT(*) as total_articles,
                        AVG(total_read_users) as avg_read_users,
                        AVG(total_read_count) as avg_read_count,
                        AVG(completion_rate) as avg_completion_rate,
                        AVG(share_rate) as avg_share_rate,
                        AVG(delivery_read_rate) as avg_delivery_rate,
                        AVG(first_share_rate) as avg_first_share_rate,
                        AVG(conversion_rate) as avg_conversion_rate,
                        MAX(total_read_users) as max_read_users,
                        MIN(total_read_users) as min_read_users,
                        SUM(total_read_users) as total_reads,
                        AVG(virality_coefficient) as avg_virality,
                        AVG(share_efficiency) as avg_share_efficiency,
                        AVG(reads_per_share) as avg_reads_per_share,
                        AVG(delivery_efficiency) as avg_delivery_efficiency
                    FROM article_operations
                    {where_clause}
                '''

                cursor = conn.execute(query, params)
                result = cursor.fetchone()

                if result:
                    stats = {
                        'total_articles': result[0],
                        'avg_read_users': round(result[1], 1) if result[1] else 0,
                        'avg_read_count': round(result[2], 1) if result[2] else 0,
                        'avg_completion_rate': round(result[3] * 100, 1) if result[3] else 0,
                        'avg_share_rate': round(result[4] * 100, 2) if result[4] else 0,
                        'avg_delivery_rate': round(result[5] * 100, 1) if result[5] else 0,
                        'avg_first_share_rate': round(result[6] * 100, 2) if result[6] else 0,
                        'avg_conversion_rate': round(result[7] * 100, 2) if result[7] else 0,
                        'max_read_users': result[8] or 0,
                        'min_read_users': result[9] or 0,
                        'total_reads': result[10] or 0,
                        'avg_virality': round(result[11], 3) if result[11] else 0,
                        'avg_share_efficiency': round(result[12], 2) if result[12] else 0,
                        'avg_reads_per_share': round(result[13], 2) if result[13] else 0,
                        'avg_delivery_efficiency': round(result[14], 3) if result[14] else 0
                    }

                    # 计算爆款率（阅读量超过平均值1.5倍的文章比例）
                    if stats['avg_read_users'] > 0:
                        viral_threshold = stats['avg_read_users'] * 1.5
                        viral_query = f'''
                            SELECT COUNT(*) * 1.0 / {stats['total_articles']} as viral_rate
                            FROM article_operations
                            {where_clause} {"AND" if where_clause else "WHERE"} total_read_users > ?
                        '''
                        viral_params = params + [viral_threshold]
                        cursor = conn.execute(viral_query, viral_params)
                        viral_rate = cursor.fetchone()[0]
                        stats['viral_rate'] = round(viral_rate * 100, 1) if viral_rate else 0
                    else:
                        stats['viral_rate'] = 0

                    return stats
                else:
                    return {}

        except Exception as e:
            self.logger.error(f"获取账号统计失败: {e}")
            return {}

    def get_top_articles(self, account_name: str = None, limit: int = 5) -> List[Dict[str, Any]]:
        """获取表现最好的文章"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row

                where_clause = ""
                params = []
                if account_name:
                    where_clause = "WHERE account_name = ?"
                    params.append(account_name)

                query = f'''
                    SELECT title, total_read_users, completion_rate, share_rate,
                           publish_date, content_type, title_length, content_url,
                           virality_coefficient, delivery_efficiency, reads_per_share
                    FROM article_operations
                    {where_clause}
                    ORDER BY total_read_users DESC
                    LIMIT ?
                '''
                params.append(limit)

                cursor = conn.execute(query, params)
                articles = []
                for row in cursor.fetchall():
                    article = {
                        'title': row['title'],
                        'total_read_users': row['total_read_users'],
                        'read_users': row['total_read_users'],  # 兼容性
                        'completion_rate': row['completion_rate'] if row['completion_rate'] else 0,
                        'share_rate': row['share_rate'] if row['share_rate'] else 0,
                        'publish_date': row['publish_date'],
                        'content_type': row['content_type'],
                        'title_length': row['title_length'],
                        'content_url': row['content_url'] if row['content_url'] else '',
                        'virality_coefficient': row['virality_coefficient'] if row['virality_coefficient'] else 0,
                        'delivery_efficiency': row['delivery_efficiency'] if row['delivery_efficiency'] else 0,
                        'reads_per_share': row['reads_per_share'] if row['reads_per_share'] else 0
                    }
                    articles.append(article)

                return articles

        except Exception as e:
            self.logger.error(f"获取顶级文章失败: {e}")
            return []

    def analyze_content_patterns(self, account_name: str = None) -> Dict[str, Any]:
        """分析内容模式"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                where_clause = ""
                params = []
                if account_name:
                    where_clause = "WHERE account_name = ?"
                    params.append(account_name)

                # 内容类型分析
                type_query = f'''
                    SELECT content_type,
                           COUNT(*) as count,
                           AVG(total_read_users) as avg_reads,
                           AVG(completion_rate) as avg_completion,
                           AVG(share_rate) as avg_share
                    FROM article_operations
                    {where_clause}
                    GROUP BY content_type
                    ORDER BY avg_reads DESC
                '''

                cursor = conn.execute(type_query, params)
                content_types = []
                for row in cursor.fetchall():
                    content_types.append({
                        'type': row[0],
                        'count': row[1],
                        'avg_reads': round(row[2], 1) if row[2] else 0,
                        'avg_completion': round(row[3] * 100, 1) if row[3] else 0,
                        'avg_share': round(row[4] * 100, 2) if row[4] else 0
                    })

                # 标题长度分析
                length_query = f'''
                    SELECT
                        CASE
                            WHEN title_length <= 10 THEN '短(≤10字)'
                            WHEN title_length <= 15 THEN '中(11-15字)'
                            WHEN title_length <= 20 THEN '长(16-20字)'
                            ELSE '超长(>20字)'
                        END as length_category,
                        COUNT(*) as count,
                        AVG(total_read_users) as avg_reads,
                        AVG(completion_rate) as avg_completion
                    FROM article_operations
                    {where_clause}
                    GROUP BY length_category
                    ORDER BY avg_reads DESC
                '''

                cursor = conn.execute(length_query, params)
                title_lengths = []
                for row in cursor.fetchall():
                    title_lengths.append({
                        'category': row[0],
                        'count': row[1],
                        'avg_reads': round(row[2], 1) if row[2] else 0,
                        'avg_completion': round(row[3] * 100, 1) if row[3] else 0
                    })

                return {
                    'content_types': content_types,
                    'title_lengths': title_lengths
                }

        except Exception as e:
            self.logger.error(f"分析内容模式失败: {e}")
            return {}

    def generate_comparison_report(self) -> str:
        """生成多账号对比报告"""
        accounts = self.get_account_list()
        if not accounts:
            return "❌ 没有找到账号数据"

        report = []
        report.append("🎬 AI视频号群运营分析报告")
        report.append("=" * 60)

        # 账号基础对比
        report.append("\n📊 账号基础对比：")
        report.append(f"{'账号':<20} {'文章数':<8} {'平均阅读':<10} {'完成率':<8} {'分享率':<8} {'爆款率':<8}")
        report.append("-" * 70)

        all_stats = {}
        for account in accounts:
            stats = self.get_account_stats(account)
            all_stats[account] = stats
            report.append(f"{account:<20} {stats['total_articles']:<8} {stats['avg_read_users']:<10} {stats['avg_completion_rate']:<7}% {stats['avg_share_rate']:<7}% {stats['viral_rate']:<7}%")

        # 找出各维度表现最好的账号
        report.append("\n🏆 各维度排名：")

        # 阅读量排名
        read_ranking = sorted(all_stats.items(), key=lambda x: x[1]['avg_read_users'], reverse=True)
        report.append(f"📈 平均阅读量: {read_ranking[0][0]} ({read_ranking[0][1]['avg_read_users']})")

        # 完成率排名
        completion_ranking = sorted(all_stats.items(), key=lambda x: x[1]['avg_completion_rate'], reverse=True)
        report.append(f"⏱️  完成率: {completion_ranking[0][0]} ({completion_ranking[0][1]['avg_completion_rate']}%)")

        # 分享率排名
        share_ranking = sorted(all_stats.items(), key=lambda x: x[1]['avg_share_rate'], reverse=True)
        report.append(f"🔄 分享率: {share_ranking[0][0]} ({share_ranking[0][1]['avg_share_rate']}%)")

        # 爆款率排名
        viral_ranking = sorted(all_stats.items(), key=lambda x: x[1]['viral_rate'], reverse=True)
        report.append(f"🔥 爆款率: {viral_ranking[0][0]} ({viral_ranking[0][1]['viral_rate']}%)")

        # 每个账号的TOP文章
        report.append("\n🔥 各账号TOP3文章：")
        for account in accounts:
            report.append(f"\n📱 {account}:")
            top_articles = self.get_top_articles(account, 3)
            for i, article in enumerate(top_articles, 1):
                report.append(f"  {i}. {article['title'][:30]}... (阅读:{article['read_users']}, 完成:{article['completion_rate']}%)")

        # 运营建议
        report.append("\n💡 运营策略建议：")

        # 基于数据给出建议
        best_reader = read_ranking[0][0]
        best_completion = completion_ranking[0][0]
        best_share = share_ranking[0][0]

        if best_reader != best_completion:
            report.append(f"📈 {best_completion} 的高完成率策略可以应用到 {best_reader}")
        if best_reader != best_share:
            report.append(f"🔄 {best_share} 的分享策略可以借鉴到其他账号")

        # 内容类型建议
        for account in accounts:
            patterns = self.analyze_content_patterns(account)
            if patterns and patterns['content_types']:
                best_type = patterns['content_types'][0]
                report.append(f"🎯 {account}: 重点发展'{best_type['type']}'类内容 (平均阅读{best_type['avg_reads']})")

        return "\n".join(report)

    def generate_account_report(self, account_name: str) -> str:
        """生成单账号详细报告"""
        stats = self.get_account_stats(account_name)
        if not stats:
            return f"❌ 账号 {account_name} 没有数据"

        report = []
        report.append(f"📱 {account_name} 运营分析报告")
        report.append("=" * 50)

        # 基础数据
        report.append(f"\n📊 基础数据:")
        report.append(f"  总文章数: {stats['total_articles']}")
        report.append(f"  总阅读量: {stats['total_reads']}")
        report.append(f"  平均阅读: {stats['avg_read_users']}")
        report.append(f"  最高阅读: {stats['max_read_users']}")
        report.append(f"  最低阅读: {stats['min_read_users']}")

        # 核心指标
        report.append(f"\n🎯 核心指标:")
        report.append(f"  完成率: {stats['avg_completion_rate']}%")
        report.append(f"  分享率: {stats['avg_share_rate']}%")
        report.append(f"  送达转化率: {stats['avg_delivery_rate']}%")
        report.append(f"  关注转化率: {stats['avg_conversion_rate']}%")
        report.append(f"  爆款率: {stats['viral_rate']}%")

        # TOP文章
        report.append(f"\n🔥 TOP5文章:")
        top_articles = self.get_top_articles(account_name, 5)
        for i, article in enumerate(top_articles, 1):
            report.append(f"  {i}. {article['title']}")
            report.append(f"     阅读:{article['read_users']} | 完成:{article['completion_rate']}% | 分享:{article['share_rate']}%")

        # 内容分析
        patterns = self.analyze_content_patterns(account_name)
        if patterns:
            report.append(f"\n📝 内容类型分析:")
            for content_type in patterns['content_types']:
                report.append(f"  {content_type['type']}: {content_type['count']}篇, 平均阅读{content_type['avg_reads']}")

            report.append(f"\n📏 标题长度分析:")
            for length in patterns['title_lengths']:
                report.append(f"  {length['category']}: {length['count']}篇, 平均阅读{length['avg_reads']}")

        # 优化建议
        report.append(f"\n💡 优化建议:")
        if stats['avg_completion_rate'] < 50:
            report.append("  ⚠️  完成率偏低，建议优化内容开头吸引力")
        if stats['avg_share_rate'] < 5:
            report.append("  ⚠️  分享率偏低，建议增加情感触发点")
        if stats['viral_rate'] < 20:
            report.append("  ⚠️  爆款率偏低，建议研究成功内容特征")

        return "\n".join(report)

def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='多账号运营分析工具')
    parser.add_argument('--account', '-a', help='分析特定账号（不指定则对比所有账号）')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       default='INFO', help='日志级别')

    args = parser.parse_args()

    # 设置日志
    setup_logging(log_level=args.log_level)
    logger = logging.getLogger(__name__)

    try:
        print("🎬 AI视频号群运营分析工具")
        print("=" * 50)

        analyzer = MultiAccountAnalyzer()

        if args.account:
            # 单账号分析
            report = analyzer.generate_account_report(args.account)
            print(report)
        else:
            # 多账号对比
            report = analyzer.generate_comparison_report()
            print(report)

    except Exception as e:
        logger.error(f"分析失败: {e}")
        print(f"❌ 分析失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()