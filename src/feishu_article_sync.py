#!/usr/bin/env python3
"""
微信公众号文章数据飞书同步器
基于卡兹克运营策略，专门用于文章级数据的多账号管理
"""

import sqlite3
import argparse
import sys
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime
import logging

# 添加项目根目录到Python路径
sys.path.append(str(Path(__file__).parent.parent))

from src.utils import setup_logging
from src.feishu_client import FeishuClient

class FeishuArticleSync:
    """飞书文章数据同步器 - 基于卡兹克策略"""

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.db_path = Path('data/wechat_analytics.db')
        self.feishu_client = FeishuClient()
        self.table_token = None

    def get_article_data_with_kaz_metrics(self) -> List[Dict[str, Any]]:
        """
        获取文章数据并计算卡兹克式运营指标
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row

                cursor = conn.execute('''
                    SELECT
                        -- 基础信息
                        account_name,
                        title,
                        publish_date,
                        content_url,

                        -- Excel原始16个字段
                        total_read_users,
                        total_read_count,
                        total_share_users,
                        total_share_count,
                        follow_after_read,
                        delivery_count,
                        message_read_count,
                        delivery_read_rate,
                        first_share_count,
                        share_generated_reads,
                        first_share_rate,
                        reads_per_share,
                        completion_rate,

                        -- 衍生的运营指标
                        virality_coefficient,
                        share_rate,
                        conversion_rate,
                        delivery_efficiency,
                        share_efficiency,

                        -- 内容特征
                        title_length,
                        content_type,
                        has_emotion_words,
                        has_numbers,

                        -- 元数据
                        import_time,
                        created_at
                    FROM article_operations
                    ORDER BY account_name, total_read_users DESC
                ''')

                articles = []
                for row in cursor.fetchall():
                    article = dict(row)

                    # 计算卡兹克式运营指标
                    article.update(self._calculate_kaz_metrics(article))

                    # 格式化数据为飞书友好格式
                    article = self._format_for_feishu(article)

                    articles.append(article)

                self.logger.info(f"获取到 {len(articles)} 篇文章数据")
                return articles

        except Exception as e:
            self.logger.error(f"获取文章数据失败: {e}")
            return []

    def _calculate_kaz_metrics(self, article: Dict[str, Any]) -> Dict[str, Any]:
        """
        计算卡兹克式运营指标
        参考公众号第一名的分析策略
        """
        try:
            read_users = article.get('total_read_users', 0)
            read_count = article.get('total_read_count', 0)
            share_users = article.get('total_share_users', 0)
            share_count = article.get('total_share_count', 0)
            delivery_count = article.get('delivery_count', 0)
            follow_count = article.get('follow_after_read', 0)
            share_generated = article.get('share_generated_reads', 0)
            first_share = article.get('first_share_count', 0)
            completion_rate = article.get('completion_rate', 0)
            first_share_rate = article.get('first_share_rate', 0)

            metrics = {}

            # 1. 传播效率指标 (卡兹克核心关注)
            metrics['viral_coefficient'] = round(share_generated / read_users, 4) if read_users > 0 else 0
            metrics['share_conversion_efficiency'] = round(share_generated / share_count, 2) if share_count > 0 else 0
            metrics['first_share_quality'] = round(first_share / share_count, 3) if share_count > 0 else 0

            # 2. 用户粘性指标
            metrics['repeat_read_rate'] = round(read_count / read_users, 2) if read_users > 0 else 0
            metrics['follow_conversion_rate'] = round(follow_count / read_users, 4) if read_users > 0 else 0

            # 3. 内容质量指标
            metrics['delivery_conversion_rate'] = round(read_users / delivery_count, 4) if delivery_count > 0 else 0
            metrics['message_click_rate'] = round(article.get('message_read_count', 0) / delivery_count, 4) if delivery_count > 0 else 0

            # 4. 传播DNA评分 (卡兹克综合指标)
            dna_score = (
                first_share_rate * 0.3 +
                completion_rate * 0.3 +
                metrics['viral_coefficient'] * 0.4
            ) * 100
            metrics['propagation_dna_score'] = round(dna_score, 1)

            # 5. 内容热度等级
            if read_users > 1000:
                metrics['content_heat_level'] = 'S级爆款'
            elif read_users > 500:
                metrics['content_heat_level'] = 'A级优质'
            elif read_users > 200:
                metrics['content_heat_level'] = 'B级合格'
            else:
                metrics['content_heat_level'] = 'C级待优化'

            # 6. 标题吸引力评分 (基于点击率)
            if delivery_count > 0:
                click_rate = read_users / delivery_count
                if click_rate > 0.3:
                    metrics['title_attraction_score'] = 'A级'
                elif click_rate > 0.15:
                    metrics['title_attraction_score'] = 'B级'
                else:
                    metrics['title_attraction_score'] = 'C级'
            else:
                metrics['title_attraction_score'] = '未知'

            # 7. 运营建议标签
            suggestions = []
            if completion_rate < 0.4:
                suggestions.append('提升内容质量')
            if metrics['viral_coefficient'] < 0.1:
                suggestions.append('优化分享引导')
            if metrics['follow_conversion_rate'] < 0.02:
                suggestions.append('加强关注引导')
            if not suggestions:
                suggestions.append('继续保持')

            metrics['operation_suggestions'] = ', '.join(suggestions[:3])  # 最多3个建议

            return metrics

        except Exception as e:
            self.logger.warning(f"计算运营指标失败: {e}")
            return {}

    def _format_for_feishu(self, article: Dict[str, Any]) -> Dict[str, Any]:
        """格式化数据为飞书友好格式"""
        try:
            # 日期格式化
            if article.get('publish_date'):
                try:
                    if len(str(article['publish_date'])) == 8:  # 20250921 格式
                        date_str = str(article['publish_date'])
                        formatted_date = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
                        article['publish_date'] = formatted_date
                except:
                    pass

            # 百分比格式化
            percentage_fields = ['completion_rate', 'delivery_read_rate', 'first_share_rate']
            for field in percentage_fields:
                if article.get(field):
                    article[f'{field}_percent'] = f"{article[field] * 100:.1f}%"

            # URL处理
            if article.get('content_url'):
                article['can_click_url'] = f"🔗 [点击阅读]({article['content_url']})"

            return article

        except Exception as e:
            self.logger.warning(f"格式化数据失败: {e}")
            return article

    def create_feishu_table_schema(self) -> List[Dict[str, Any]]:
        """
        创建飞书多维表格的字段结构
        基于Excel 16个字段 + 卡兹克运营指标 + 多账号管理
        """
        fields = [
            # 多账号管理维度
            {
                "field_name": "账号名称",
                "field_type": "text",
                "description": "微信公众号账号名称"
            },
            {
                "field_name": "发布日期",
                "field_type": "date",
                "description": "文章发布日期"
            },
            {
                "field_name": "内容标题",
                "field_type": "text",
                "description": "文章标题"
            },
            {
                "field_name": "文章链接",
                "field_type": "url",
                "description": "微信文章原文链接"
            },

            # Excel原始16个字段的核心指标
            {
                "field_name": "总阅读人数",
                "field_type": "number",
                "description": "文章总阅读人数"
            },
            {
                "field_name": "总阅读次数",
                "field_type": "number",
                "description": "文章总阅读次数"
            },
            {
                "field_name": "阅读完成率",
                "field_type": "number",
                "description": "用户阅读完成率"
            },
            {
                "field_name": "总分享人数",
                "field_type": "number",
                "description": "分享该文章的人数"
            },
            {
                "field_name": "总分享次数",
                "field_type": "number",
                "description": "文章总分享次数"
            },
            {
                "field_name": "首次分享率",
                "field_type": "number",
                "description": "首次分享率指标"
            },
            {
                "field_name": "分享产生阅读次数",
                "field_type": "number",
                "description": "通过分享产生的阅读次数"
            },
            {
                "field_name": "每次分享带来阅读次数",
                "field_type": "number",
                "description": "平均每次分享带来的阅读数"
            },
            {
                "field_name": "阅读后关注人数",
                "field_type": "number",
                "description": "阅读文章后关注的人数"
            },
            {
                "field_name": "送达人数",
                "field_type": "number",
                "description": "文章送达人数"
            },
            {
                "field_name": "送达阅读率",
                "field_type": "number",
                "description": "送达后的阅读转化率"
            },
            {
                "field_name": "公众号消息阅读次数",
                "field_type": "number",
                "description": "从公众号消息点击的阅读次数"
            },

            # 卡兹克式运营指标
            {
                "field_name": "传播DNA评分",
                "field_type": "number",
                "description": "综合传播能力评分"
            },
            {
                "field_name": "病毒传播系数",
                "field_type": "number",
                "description": "内容病毒传播能力"
            },
            {
                "field_name": "分享转化效率",
                "field_type": "number",
                "description": "每次分享的转化效率"
            },
            {
                "field_name": "关注转化率",
                "field_type": "number",
                "description": "阅读转关注的转化率"
            },
            {
                "field_name": "重复阅读率",
                "field_type": "number",
                "description": "用户重复阅读的比率"
            },
            {
                "field_name": "内容热度等级",
                "field_type": "single_select",
                "description": "内容热度分级",
                "options": ["S级爆款", "A级优质", "B级合格", "C级待优化"]
            },
            {
                "field_name": "标题吸引力评分",
                "field_type": "single_select",
                "description": "标题吸引力评分",
                "options": ["A级", "B级", "C级", "未知"]
            },
            {
                "field_name": "运营建议",
                "field_type": "text",
                "description": "基于数据的运营优化建议"
            },

            # 内容特征维度
            {
                "field_name": "内容类型",
                "field_type": "single_select",
                "description": "内容分类",
                "options": ["tutorial", "news", "analysis", "tools", "opinion", "other"]
            },
            {
                "field_name": "标题长度",
                "field_type": "number",
                "description": "标题字符长度"
            },
            {
                "field_name": "情感词汇",
                "field_type": "checkbox",
                "description": "是否包含情感词汇"
            },

            # 时间维度
            {
                "field_name": "导入时间",
                "field_type": "datetime",
                "description": "数据导入时间"
            }
        ]

        return fields

    def create_or_get_table(self, table_name: str = "AI视频号群文章运营数据") -> str:
        """创建或获取飞书多维表格"""
        try:
            # 认证飞书
            self.feishu_client.authenticate()

            # 创建表格字段结构
            fields = self.create_feishu_table_schema()

            # 创建或获取表格
            self.logger.info(f"创建飞书表格: {table_name}")
            table_token = self.feishu_client.create_table(
                name=table_name,
                fields=fields
            )

            self.table_token = table_token
            self.logger.info(f"✅ 飞书表格创建成功: {table_token}")
            return table_token

        except Exception as e:
            self.logger.error(f"创建飞书表格失败: {e}")
            raise

    def sync_articles_to_feishu(self, table_token: str = None) -> Dict[str, Any]:
        """同步文章数据到飞书"""
        try:
            if not table_token:
                table_token = self.table_token

            if not table_token:
                table_token = self.create_or_get_table()

            # 获取文章数据
            articles = self.get_article_data_with_kaz_metrics()
            if not articles:
                return {"success": False, "message": "没有数据需要同步"}

            # 同步到飞书
            self.logger.info(f"开始同步 {len(articles)} 篇文章到飞书")

            synced_count = 0
            failed_count = 0

            for article in articles:
                try:
                    # 转换为飞书记录格式
                    record = self._convert_to_feishu_record(article)

                    # 添加到飞书表格
                    self.feishu_client.add_record(table_token, record)
                    synced_count += 1

                    self.logger.debug(f"同步成功: {article.get('title', 'Unknown')[:30]}...")

                except Exception as e:
                    failed_count += 1
                    self.logger.error(f"同步文章失败: {e}")

            result = {
                "success": True,
                "synced_count": synced_count,
                "failed_count": failed_count,
                "table_token": table_token,
                "message": f"✅ 成功同步 {synced_count} 篇文章到飞书"
            }

            self.logger.info(result["message"])
            return result

        except Exception as e:
            self.logger.error(f"飞书同步失败: {e}")
            return {"success": False, "message": f"同步失败: {e}"}

    def _convert_to_feishu_record(self, article: Dict[str, Any]) -> Dict[str, Any]:
        """转换文章数据为飞书记录格式"""
        try:
            record = {
                "账号名称": article.get('account_name', ''),
                "发布日期": article.get('publish_date', ''),
                "内容标题": article.get('title', ''),
                "文章链接": article.get('content_url', ''),

                # Excel 16字段核心指标
                "总阅读人数": article.get('total_read_users', 0),
                "总阅读次数": article.get('total_read_count', 0),
                "阅读完成率": round(article.get('completion_rate', 0), 4),
                "总分享人数": article.get('total_share_users', 0),
                "总分享次数": article.get('total_share_count', 0),
                "首次分享率": round(article.get('first_share_rate', 0), 4),
                "分享产生阅读次数": article.get('share_generated_reads', 0),
                "每次分享带来阅读次数": round(article.get('reads_per_share', 0), 2),
                "阅读后关注人数": article.get('follow_after_read', 0),
                "送达人数": article.get('delivery_count', 0),
                "送达阅读率": round(article.get('delivery_read_rate', 0), 4),
                "公众号消息阅读次数": article.get('message_read_count', 0),

                # 卡兹克运营指标
                "传播DNA评分": article.get('propagation_dna_score', 0),
                "病毒传播系数": article.get('viral_coefficient', 0),
                "分享转化效率": article.get('share_conversion_efficiency', 0),
                "关注转化率": article.get('follow_conversion_rate', 0),
                "重复阅读率": article.get('repeat_read_rate', 0),
                "内容热度等级": article.get('content_heat_level', 'C级待优化'),
                "标题吸引力评分": article.get('title_attraction_score', '未知'),
                "运营建议": article.get('operation_suggestions', ''),

                # 内容特征
                "内容类型": article.get('content_type', 'other'),
                "标题长度": article.get('title_length', 0),
                "情感词汇": article.get('has_emotion_words', False),

                # 时间维度
                "导入时间": article.get('import_time', datetime.now().isoformat())
            }

            return record

        except Exception as e:
            self.logger.error(f"转换记录格式失败: {e}")
            return {}

def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(description='微信文章数据飞书同步工具')
    parser.add_argument('--create-table', action='store_true', help='创建新的飞书表格')
    parser.add_argument('--sync', action='store_true', help='同步数据到飞书')
    parser.add_argument('--table-name', default='AI视频号群文章运营数据', help='飞书表格名称')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       default='INFO', help='日志级别')

    args = parser.parse_args()

    # 设置日志
    setup_logging(log_level=args.log_level)
    logger = logging.getLogger(__name__)

    try:
        sync_client = FeishuArticleSync()

        if args.create_table:
            print("🚀 创建飞书多维表格...")
            table_token = sync_client.create_or_get_table(args.table_name)
            print(f"✅ 表格创建成功: {table_token}")

        if args.sync:
            print("📊 同步文章数据到飞书...")
            result = sync_client.sync_articles_to_feishu()
            if result["success"]:
                print(f"✅ {result['message']}")
                print(f"📋 表格链接: https://feishu.cn/base/{result.get('table_token', '')}")
            else:
                print(f"❌ {result['message']}")

        if not args.create_table and not args.sync:
            print("请指定操作: --create-table 或 --sync")

    except Exception as e:
        logger.error(f"程序执行失败: {e}")
        print(f"❌ 执行失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()