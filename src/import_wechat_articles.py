#!/usr/bin/env python3
"""
微信公众号文章级数据导入工具
专门处理文章级别的运营数据，支持精细化分析
"""

import pandas as pd
import argparse
import sys
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import logging
import sqlite3
import re

# 添加项目根目录到Python路径
sys.path.append(str(Path(__file__).parent.parent))

from src.utils import setup_logging

class WeChatArticlesImporter:
    """微信文章级数据导入器"""

    def __init__(self, account_name: str = None):
        self.logger = logging.getLogger(__name__)
        self.db_path = Path('data/wechat_analytics.db')
        self.db_path.parent.mkdir(exist_ok=True)
        self.account_name = account_name

    def parse_excel(self, file_path: str) -> List[Dict[str, Any]]:
        """
        解析微信导出的文章级Excel文件

        Args:
            file_path: Excel文件路径

        Returns:
            标准化的文章数据列表
        """
        try:
            self.logger.info(f"开始解析文章级Excel文件: {file_path}")

            # 读取Excel文件
            df = pd.read_excel(file_path)
            self.logger.info(f"读取到 {len(df)} 篇文章数据")

            # 显示列名
            self.logger.info(f"数据列名: {list(df.columns)}")

            # 转换为标准格式
            articles = []
            for index, row in df.iterrows():
                article = self._normalize_article_row(row, index)
                if article:
                    articles.append(article)

            self.logger.info(f"成功解析 {len(articles)} 篇文章")
            return articles

        except Exception as e:
            self.logger.error(f"解析Excel文件失败: {e}")
            raise

    def _normalize_article_row(self, row: pd.Series, index: int) -> Optional[Dict[str, Any]]:
        """
        标准化单篇文章数据

        Args:
            row: pandas行数据
            index: 行索引

        Returns:
            标准化的文章数据字典
        """
        try:
            # 字段映射 - 基于weixingongzhonghap.xls的实际16个字段
            field_mapping = {
                '内容标题': 'title',
                '发表时间': 'publish_date',
                '总阅读人数': 'total_read_users',
                '总阅读次数': 'total_read_count',
                '总分享人数': 'total_share_users',
                '总分享次数': 'total_share_count',
                '阅读后关注人数': 'follow_after_read',
                '送达人数': 'delivery_count',
                '公众号消息阅读次数': 'message_read_count',
                '送达阅读率': 'delivery_read_rate',
                '首次分享次数': 'first_share_count',
                '分享产生阅读次数': 'share_generated_reads',
                '首次分享率': 'first_share_rate',
                '每次分享带来阅读次数': 'reads_per_share',
                '阅读完成率': 'completion_rate',
                '内容url': 'content_url'
            }

            article = {}

            # 映射基础字段
            for excel_col, std_field in field_mapping.items():
                if excel_col in row.index and pd.notna(row[excel_col]):
                    value = row[excel_col]

                    # 特殊处理
                    if std_field == 'publish_date':
                        article[std_field] = self._parse_date(value)
                    elif std_field in ['delivery_read_rate', 'first_share_rate', 'completion_rate', 'reads_per_share']:
                        # 比率字段
                        article[std_field] = float(value) if value != 0 else 0.0
                    elif std_field in ['total_read_users', 'total_read_count', 'total_share_users',
                                     'total_share_count', 'follow_after_read', 'delivery_count',
                                     'message_read_count', 'first_share_count', 'share_generated_reads']:
                        # 数值字段
                        article[std_field] = int(value) if pd.notna(value) else 0
                    else:
                        article[std_field] = str(value)

            # 必须有标题
            if 'title' not in article or not article['title']:
                self.logger.warning(f"第{index+1}行缺少标题，跳过")
                return None

            # 计算衍生指标
            self._calculate_derived_metrics(article)

            # 内容特征分析
            self._analyze_content_features(article)

            # 添加导入信息
            article['source'] = 'article_import'
            article['import_time'] = datetime.now().isoformat()
            article['excel_row'] = index + 1
            article['account_name'] = self.account_name or 'unknown'

            return article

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

    def _calculate_derived_metrics(self, article: Dict[str, Any]):
        """计算衍生指标"""
        try:
            # 确保基础字段存在
            read_users = article.get('total_read_users', 0)
            read_count = article.get('total_read_count', 0)
            share_users = article.get('total_share_users', 0)
            share_count = article.get('total_share_count', 0)
            delivery_count = article.get('delivery_count', 0)
            follow_count = article.get('follow_after_read', 0)

            # 计算关键运营指标
            article['avg_reads_per_user'] = round(read_count / read_users, 2) if read_users > 0 else 0
            article['share_rate'] = round(share_users / read_users, 4) if read_users > 0 else 0
            article['virality_coefficient'] = round(share_count / read_users, 4) if read_users > 0 else 0
            article['conversion_rate'] = round(follow_count / read_users, 4) if read_users > 0 else 0
            article['engagement_score'] = round((share_count + follow_count) / read_users, 4) if read_users > 0 else 0

            # 传播效率指标
            article['delivery_efficiency'] = round(read_users / delivery_count, 4) if delivery_count > 0 else 0
            article['share_efficiency'] = round(article.get('share_generated_reads', 0) / share_count, 2) if share_count > 0 else 0

        except Exception as e:
            self.logger.warning(f"计算衍生指标失败: {e}")

    def _analyze_content_features(self, article: Dict[str, Any]):
        """分析内容特征"""
        try:
            title = article.get('title', '')

            # 标题特征
            article['title_length'] = len(title)
            article['title_word_count'] = len(title.split())

            # 情感词汇检测
            emotion_words = ['牛逼', '免费', '实用', '最新', '必看', '重要', '独家', '首发', '深度']
            article['has_emotion_words'] = any(word in title for word in emotion_words)

            # 数字检测
            article['has_numbers'] = bool(re.search(r'\d+', title))

            # 特殊符号检测
            article['has_exclamation'] = '！' in title or '!' in title
            article['has_question'] = '？' in title or '?' in title

            # 内容类型推断
            content_types = {
                'tutorial': ['教程', '指南', '手册', '攻略', '方法'],
                'news': ['最新', '重要', '发布', '更新', '消息'],
                'analysis': ['分析', '解读', '深度', '研究', '报告'],
                'tools': ['工具', '资源', '下载', '免费', '开源'],
                'opinion': ['观点', '思考', '看法', '评论', '反思']
            }

            article['content_type'] = 'other'
            for type_name, keywords in content_types.items():
                if any(keyword in title for keyword in keywords):
                    article['content_type'] = type_name
                    break

        except Exception as e:
            self.logger.warning(f"分析内容特征失败: {e}")

    def create_database_table(self):
        """创建文章运营数据表"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS article_operations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        title TEXT NOT NULL,
                        publish_date TEXT NOT NULL,

                        -- 基础阅读指标
                        total_read_users INTEGER DEFAULT 0,
                        total_read_count INTEGER DEFAULT 0,
                        total_share_users INTEGER DEFAULT 0,
                        total_share_count INTEGER DEFAULT 0,

                        -- 高级指标
                        follow_after_read INTEGER DEFAULT 0,
                        delivery_count INTEGER DEFAULT 0,
                        message_read_count INTEGER DEFAULT 0,
                        first_share_count INTEGER DEFAULT 0,
                        share_generated_reads INTEGER DEFAULT 0,

                        -- 核心运营指标 (卡兹克风格)
                        collect_count INTEGER DEFAULT 0,
                        collect_users INTEGER DEFAULT 0,
                        original_read_count INTEGER DEFAULT 0,
                        original_read_users INTEGER DEFAULT 0,
                        avg_read_duration REAL DEFAULT 0,
                        next_day_share_count INTEGER DEFAULT 0,
                        like_count INTEGER DEFAULT 0,
                        like_users INTEGER DEFAULT 0,

                        -- 比率指标
                        delivery_read_rate REAL DEFAULT 0,
                        first_share_rate REAL DEFAULT 0,
                        completion_rate REAL DEFAULT 0,
                        reads_per_share REAL DEFAULT 0,

                        -- 衍生指标
                        avg_reads_per_user REAL DEFAULT 0,
                        share_rate REAL DEFAULT 0,
                        virality_coefficient REAL DEFAULT 0,
                        conversion_rate REAL DEFAULT 0,
                        engagement_score REAL DEFAULT 0,
                        delivery_efficiency REAL DEFAULT 0,
                        share_efficiency REAL DEFAULT 0,

                        -- 内容特征
                        title_length INTEGER DEFAULT 0,
                        title_word_count INTEGER DEFAULT 0,
                        has_emotion_words BOOLEAN DEFAULT 0,
                        has_numbers BOOLEAN DEFAULT 0,
                        has_exclamation BOOLEAN DEFAULT 0,
                        has_question BOOLEAN DEFAULT 0,
                        content_type TEXT DEFAULT 'other',

                        -- 元数据
                        content_url TEXT,
                        source TEXT,
                        import_time TEXT,
                        excel_row INTEGER,
                        account_name TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                        UNIQUE(title, publish_date, account_name)
                    )
                ''')

                # 创建索引
                conn.execute('CREATE INDEX IF NOT EXISTS idx_article_ops_date ON article_operations(publish_date)')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_article_ops_read_users ON article_operations(total_read_users)')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_article_ops_content_type ON article_operations(content_type)')
                conn.execute('CREATE INDEX IF NOT EXISTS idx_article_ops_engagement ON article_operations(engagement_score)')

                self.logger.info("文章运营数据表创建成功")

        except Exception as e:
            self.logger.error(f"创建数据库表失败: {e}")
            raise

    def save_to_database(self, articles: List[Dict[str, Any]]) -> Dict[str, Any]:
        """保存文章数据到数据库"""
        try:
            self.logger.info(f"开始保存 {len(articles)} 篇文章到数据库")

            # 确保表存在
            self.create_database_table()

            inserted = 0
            updated = 0
            errors = 0

            with sqlite3.connect(self.db_path) as conn:
                for article in articles:
                    try:
                        # 检查是否已存在（基于标题、发布日期和账号）
                        cursor = conn.execute(
                            'SELECT id FROM article_operations WHERE title = ? AND publish_date = ? AND account_name = ?',
                            (article['title'], article['publish_date'], article['account_name'])
                        )
                        existing = cursor.fetchone()

                        if existing:
                            # 更新现有记录
                            update_sql = '''
                                UPDATE article_operations SET
                                    total_read_users = ?, total_read_count = ?,
                                    total_share_users = ?, total_share_count = ?,
                                    follow_after_read = ?, delivery_count = ?,
                                    message_read_count = ?, first_share_count = ?,
                                    share_generated_reads = ?, delivery_read_rate = ?,
                                    first_share_rate = ?, completion_rate = ?, reads_per_share = ?,
                                    avg_reads_per_user = ?, share_rate = ?, virality_coefficient = ?,
                                    conversion_rate = ?, engagement_score = ?, delivery_efficiency = ?,
                                    share_efficiency = ?, title_length = ?, title_word_count = ?,
                                    has_emotion_words = ?, has_numbers = ?, has_exclamation = ?,
                                    has_question = ?, content_type = ?, content_url = ?,
                                    source = ?, import_time = ?, excel_row = ?, account_name = ?
                                WHERE title = ? AND publish_date = ? AND account_name = ?
                            '''
                            values = [
                                article.get('total_read_users', 0), article.get('total_read_count', 0),
                                article.get('total_share_users', 0), article.get('total_share_count', 0),
                                article.get('follow_after_read', 0), article.get('delivery_count', 0),
                                article.get('message_read_count', 0), article.get('first_share_count', 0),
                                article.get('share_generated_reads', 0), article.get('delivery_read_rate', 0),
                                article.get('first_share_rate', 0), article.get('completion_rate', 0),
                                article.get('reads_per_share', 0), article.get('avg_reads_per_user', 0),
                                article.get('share_rate', 0), article.get('virality_coefficient', 0),
                                article.get('conversion_rate', 0), article.get('engagement_score', 0),
                                article.get('delivery_efficiency', 0), article.get('share_efficiency', 0),
                                article.get('title_length', 0), article.get('title_word_count', 0),
                                article.get('has_emotion_words', False), article.get('has_numbers', False),
                                article.get('has_exclamation', False), article.get('has_question', False),
                                article.get('content_type', 'other'), article.get('content_url', ''),
                                article.get('source', ''), article.get('import_time', ''),
                                article.get('excel_row', 0), article.get('account_name', 'unknown'),
                                article['title'], article['publish_date'], article['account_name']
                            ]
                            conn.execute(update_sql, values)
                            updated += 1
                        else:
                            # 插入新记录
                            insert_sql = '''
                                INSERT INTO article_operations (
                                    title, publish_date, total_read_users, total_read_count,
                                    total_share_users, total_share_count, follow_after_read, delivery_count,
                                    message_read_count, first_share_count, share_generated_reads,
                                    delivery_read_rate, first_share_rate, completion_rate, reads_per_share,
                                    avg_reads_per_user, share_rate, virality_coefficient, conversion_rate,
                                    engagement_score, delivery_efficiency, share_efficiency, title_length,
                                    title_word_count, has_emotion_words, has_numbers, has_exclamation,
                                    has_question, content_type, content_url, source, import_time, excel_row, account_name
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            '''
                            values = [
                                article['title'], article['publish_date'],
                                article.get('total_read_users', 0), article.get('total_read_count', 0),
                                article.get('total_share_users', 0), article.get('total_share_count', 0),
                                article.get('follow_after_read', 0), article.get('delivery_count', 0),
                                article.get('message_read_count', 0), article.get('first_share_count', 0),
                                article.get('share_generated_reads', 0), article.get('delivery_read_rate', 0),
                                article.get('first_share_rate', 0), article.get('completion_rate', 0),
                                article.get('reads_per_share', 0), article.get('avg_reads_per_user', 0),
                                article.get('share_rate', 0), article.get('virality_coefficient', 0),
                                article.get('conversion_rate', 0), article.get('engagement_score', 0),
                                article.get('delivery_efficiency', 0), article.get('share_efficiency', 0),
                                article.get('title_length', 0), article.get('title_word_count', 0),
                                article.get('has_emotion_words', False), article.get('has_numbers', False),
                                article.get('has_exclamation', False), article.get('has_question', False),
                                article.get('content_type', 'other'), article.get('content_url', ''),
                                article.get('source', ''), article.get('import_time', ''),
                                article.get('excel_row', 0), article.get('account_name', 'unknown')
                            ]
                            conn.execute(insert_sql, values)
                            inserted += 1

                    except Exception as e:
                        self.logger.error(f"保存单篇文章失败: {e}")
                        errors += 1

            result = {
                'total_processed': len(articles),
                'inserted': inserted,
                'updated': updated,
                'errors': errors,
                'success': errors == 0
            }

            self.logger.info(f"文章数据保存完成: {result}")
            return result

        except Exception as e:
            self.logger.error(f"保存数据失败: {e}")
            raise

    def get_summary_stats(self) -> Dict[str, Any]:
        """获取数据库统计信息"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                # 总文章数
                total_count = conn.execute('SELECT COUNT(*) FROM article_operations').fetchone()[0]

                # 日期范围
                date_range = conn.execute('''
                    SELECT MIN(publish_date) as min_date, MAX(publish_date) as max_date
                    FROM article_operations
                ''').fetchone()

                # 内容类型分布
                content_types = conn.execute('''
                    SELECT content_type, COUNT(*) as count
                    FROM article_operations
                    GROUP BY content_type
                    ORDER BY count DESC
                ''').fetchall()

                # 总阅读量
                total_reads = conn.execute('SELECT SUM(total_read_users) FROM article_operations').fetchone()[0] or 0

                # 平均互动指标
                avg_metrics = conn.execute('''
                    SELECT
                        AVG(total_read_users) as avg_reads,
                        AVG(share_rate) as avg_share_rate,
                        AVG(completion_rate) as avg_completion_rate,
                        AVG(engagement_score) as avg_engagement
                    FROM article_operations
                ''').fetchone()

                return {
                    'total_articles': total_count,
                    'date_range': {'min': date_range[0], 'max': date_range[1]} if date_range[0] else {},
                    'content_types': [{'type': ct[0], 'count': ct[1]} for ct in content_types],
                    'total_reads': total_reads,
                    'avg_reads': round(avg_metrics[0], 1) if avg_metrics[0] else 0,
                    'avg_share_rate': round(avg_metrics[1] * 100, 2) if avg_metrics[1] else 0,
                    'avg_completion_rate': round(avg_metrics[2] * 100, 2) if avg_metrics[2] else 0,
                    'avg_engagement': round(avg_metrics[3], 3) if avg_metrics[3] else 0
                }

        except Exception as e:
            self.logger.error(f"获取统计信息失败: {e}")
            return {}

    def process_file(self, file_path: str) -> Dict[str, Any]:
        """处理整个Excel文件"""
        # 检查文件是否存在
        if not Path(file_path).exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        # 解析Excel
        articles = self.parse_excel(file_path)

        if not articles:
            raise ValueError("未能从Excel文件中解析到任何文章数据")

        # 保存到数据库
        result = self.save_to_database(articles)

        # 获取数据库统计
        db_stats = self.get_summary_stats()

        return {
            'file_path': file_path,
            'total_articles': len(articles),
            'save_result': result,
            'database_stats': db_stats,
            'success': True
        }

def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='微信公众号文章级数据导入工具')
    parser.add_argument('--file', '-f', required=True, help='微信导出的Excel文件路径')
    parser.add_argument('--account', '-a', required=True, help='账号名称（如：西羊石AI视频）')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       default='INFO', help='日志级别')

    args = parser.parse_args()

    # 设置日志
    setup_logging(log_level=args.log_level)
    logger = logging.getLogger(__name__)

    try:
        print("🚀 微信公众号文章级数据导入工具")
        print("=" * 60)

        # 创建导入器
        importer = WeChatArticlesImporter(account_name=args.account)

        # 处理文件
        result = importer.process_file(args.file)

        print(f"✅ 导入成功!")
        print(f"📁 文件: {result['file_path']}")
        print(f"📊 处理文章数: {result['total_articles']}")
        print(f"💾 保存结果: 新增{result['save_result']['inserted']}, 更新{result['save_result']['updated']}")

        db_stats = result['database_stats']
        print(f"📈 数据库统计:")
        print(f"  - 总文章数: {db_stats['total_articles']}")
        if db_stats['date_range']:
            print(f"  - 日期范围: {db_stats['date_range']['min']} 到 {db_stats['date_range']['max']}")
        print(f"  - 总阅读量: {db_stats['total_reads']}")
        print(f"  - 平均阅读: {db_stats['avg_reads']}")
        print(f"  - 平均分享率: {db_stats['avg_share_rate']}%")
        print(f"  - 平均完读率: {db_stats['avg_completion_rate']}%")

        if db_stats['content_types']:
            types_str = ', '.join([f"{ct['type']}({ct['count']})" for ct in db_stats['content_types']])
            print(f"  - 内容类型: {types_str}")

        print()
        print("🔄 下一步操作:")
        print("1. 分析数据: python src/analyze_articles.py")
        print("2. 同步到飞书: python src/feishu_article_sync.py --new-table")
        print("3. 查看数据: sqlite3 data/wechat_analytics.db")

    except Exception as e:
        logger.error(f"导入失败: {e}")
        print(f"❌ 导入失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()