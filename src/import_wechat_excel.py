#!/usr/bin/env python3
"""
微信公众号Excel数据导入工具
用于处理从微信公众平台导出的数据文件
"""

import pandas as pd
import argparse
import sys
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import logging

# 添加项目根目录到Python路径
sys.path.append(str(Path(__file__).parent.parent))

from src.local_storage import LocalStorage
from src.utils import setup_logging

class WeChatExcelImporter:
    """微信Excel数据导入器"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.storage = LocalStorage()

    def parse_excel(self, file_path: str) -> List[Dict[str, Any]]:
        """
        解析微信导出的Excel文件

        Args:
            file_path: Excel文件路径

        Returns:
            标准化的文章数据列表
        """
        try:
            self.logger.info(f"开始解析Excel文件: {file_path}")

            # 读取Excel文件（可能有多个sheet）
            excel_file = pd.ExcelFile(file_path)
            self.logger.info(f"发现工作表: {excel_file.sheet_names}")

            # 通常微信数据在第一个sheet
            df = pd.read_excel(file_path, sheet_name=0)
            self.logger.info(f"读取到 {len(df)} 行数据")

            # 显示列名，帮助用户了解数据结构
            self.logger.info(f"数据列名: {list(df.columns)}")

            # 转换为标准格式
            articles = []
            for index, row in df.iterrows():
                article = self._normalize_row(row, index)
                if article:
                    articles.append(article)

            self.logger.info(f"成功解析 {len(articles)} 篇文章数据")
            return articles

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
            标准化的文章数据字典
        """
        try:
            # 常见的微信导出字段映射
            field_mapping = {
                # 基本信息
                '标题': 'title',
                '文章标题': 'title',
                '图文消息标题': 'title',

                # 时间
                '发送时间': 'publish_date',
                '发布时间': 'publish_date',
                '推送时间': 'publish_date',

                # 基础指标
                '阅读人数': 'read_count',
                '阅读次数': 'read_count',
                '图文页阅读人数': 'read_count',
                '图文页阅读次数': 'read_count',

                '点赞数': 'like_count',
                '好看数': 'like_count',
                '在看数': 'like_count',

                '分享转发人数': 'share_count',
                '分享转发次数': 'share_count',

                '留言数': 'comment_count',
                '评论数': 'comment_count',

                '收藏数': 'collect_count',

                # 高级指标
                '平均阅读时长': 'avg_read_time',
                '完读率': 'completion_rate',
                '原文页阅读人数': 'original_read_count',
                '原文页阅读次数': 'original_read_count'
            }

            article = {}

            # 映射已知字段
            for excel_col, std_field in field_mapping.items():
                if excel_col in row.index and pd.notna(row[excel_col]):
                    value = row[excel_col]

                    # 特殊处理
                    if std_field == 'publish_date':
                        article[std_field] = self._parse_date(value)
                    elif std_field == 'completion_rate' and isinstance(value, str) and '%' in value:
                        article[std_field] = float(value.replace('%', '')) / 100
                    elif std_field in ['read_count', 'like_count', 'share_count', 'comment_count', 'collect_count']:
                        article[std_field] = self._parse_number(value)
                    else:
                        article[std_field] = value

            # 必须有标题
            if 'title' not in article:
                self.logger.warning(f"第{index+1}行缺少标题，跳过")
                return None

            # 设置默认值
            self._set_defaults(article)

            # 添加导入信息
            article['source'] = 'excel_import'
            article['import_time'] = datetime.now().isoformat()
            article['excel_row'] = index + 1

            return article

        except Exception as e:
            self.logger.error(f"处理第{index+1}行数据失败: {e}")
            return None

    def _parse_date(self, date_value) -> str:
        """解析日期"""
        try:
            if isinstance(date_value, str):
                # 尝试多种日期格式
                for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y-%m-%d %H:%M:%S', '%Y/%m/%d %H:%M:%S']:
                    try:
                        dt = datetime.strptime(date_value, fmt)
                        return dt.strftime('%Y-%m-%d')
                    except ValueError:
                        continue

            elif hasattr(date_value, 'strftime'):
                return date_value.strftime('%Y-%m-%d')

            return str(date_value)[:10]  # 截取前10位作为日期

        except Exception:
            return datetime.now().strftime('%Y-%m-%d')

    def _parse_number(self, value) -> int:
        """解析数字"""
        try:
            if isinstance(value, (int, float)):
                return int(value)
            elif isinstance(value, str):
                # 移除逗号和其他字符
                clean_value = value.replace(',', '').replace(' ', '')
                return int(float(clean_value))
            return 0
        except:
            return 0

    def _set_defaults(self, article: Dict[str, Any]):
        """设置默认值"""
        defaults = {
            'read_count': 0,
            'like_count': 0,
            'share_count': 0,
            'comment_count': 0,
            'collect_count': 0,
            'avg_read_time': '0分钟',
            'completion_rate': 0.0,
            'delivery_rate': 1.0,
            'first_share_count': 0,
            'first_share_rate': 0.0,
            'next_day_share_count': 0,
            'next_day_like_count': 0,
            'next_day_repost_ratio': 0.0
        }

        for key, default_value in defaults.items():
            if key not in article:
                article[key] = default_value

    def save_to_database(self, articles: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        保存数据到数据库

        Args:
            articles: 文章数据列表

        Returns:
            保存结果统计
        """
        try:
            self.logger.info(f"开始保存 {len(articles)} 篇文章到数据库")

            # 使用LocalStorage的批量保存方法
            result = self.storage.save_to_sqlite(articles, {
                'account_name': 'Excel导入',
                'import_source': 'excel',
                'import_time': datetime.now().isoformat()
            })

            self.logger.info(f"数据保存完成: {result}")
            return result

        except Exception as e:
            self.logger.error(f"保存数据失败: {e}")
            raise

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
        articles = self.parse_excel(file_path)

        if not articles:
            raise ValueError("未能从Excel文件中解析到任何数据")

        # 保存到数据库
        result = self.save_to_database(articles)

        return {
            'file_path': file_path,
            'total_articles': len(articles),
            'save_result': result,
            'success': True
        }

def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='微信公众号Excel数据导入工具')
    parser.add_argument('--file', '-f', required=True, help='微信导出的Excel文件路径')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       default='INFO', help='日志级别')

    args = parser.parse_args()

    # 设置日志
    setup_logging(level=args.log_level)
    logger = logging.getLogger(__name__)

    try:
        print("🚀 微信公众号Excel数据导入工具")
        print("=" * 50)

        # 创建导入器
        importer = WeChatExcelImporter()

        # 处理文件
        result = importer.process_file(args.file)

        print(f"✅ 导入成功!")
        print(f"📁 文件: {result['file_path']}")
        print(f"📊 导入文章数: {result['total_articles']}")
        print(f"💾 保存结果: {result['save_result']}")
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