#!/usr/bin/env python3
"""
多账号数据同步到飞书 - 包含账号字段
测试所有账号数据同步到单个飞书表格，支持账号字段区分
"""

import sqlite3
from datetime import datetime
from src.feishu_client import FeishuClient
from src.utils import setup_logging
import requests

setup_logging()

def calculate_advanced_metrics(row):
    """计算高级运营指标"""
    total_read_users = row[2] or 0
    total_read_count = row[3] or 0
    total_share_users = row[4] or 0
    total_share_count = row[5] or 0
    completion_rate = row[17] or 0
    first_share_rate = row[18] or 0
    delivery_count = row[7] or 0

    # 计算深度指标
    repeat_read_rate = ((total_read_count - total_read_users) / total_read_users * 100) if total_read_users > 0 else 0
    share_conversion_rate = (total_share_users / total_read_users * 100) if total_read_users > 0 else 0
    attention_conversion_rate = (row[6] / total_read_users * 100) if total_read_users > 0 else 0  # 关注转化率
    delivery_read_rate = min((total_read_users / delivery_count * 100) if delivery_count > 0 else 0, 100)

    # 内容质量评分
    content_quality_score = completion_rate * (1 + repeat_read_rate/100)
    title_attraction_score = delivery_read_rate

    # 传播效率
    viral_coefficient = (row[11] / row[10]) if row[10] > 0 else 0  # 分享产生阅读次数/首次分享次数

    return {
        'viral_coefficient': round(viral_coefficient, 2),
        'next_day_share_count': row[15] or 0,
        'next_day_share_ratio': round(((row[15] or 0) / total_share_count * 100) if total_share_count > 0 else 0, 2),
        'repeat_read_rate': round(repeat_read_rate, 2),
        'share_conversion_rate': round(share_conversion_rate, 2),
        'attention_conversion_rate': round(attention_conversion_rate, 2),
        'content_quality_score': round(content_quality_score, 2),
        'title_attraction_score': round(title_attraction_score, 2)
    }

def get_correct_table_id(feishu_client, app_token):
    """动态获取正确的table_id"""
    if hasattr(feishu_client, 'table_cache') and app_token in feishu_client.table_cache:
        table_id = feishu_client.table_cache[app_token].get('table_id')
        if table_id:
            return table_id

    # 通过API获取
    url = f"{feishu_client.BITABLE_URL}/apps/{app_token}/tables"
    response = requests.get(url, headers=feishu_client._get_headers())
    if response.status_code == 200:
        data = response.json()
        if data.get('code') == 0 and data.get('data', {}).get('items'):
            return data['data']['items'][0]['table_id']

    return None

def sync_multi_account_to_feishu():
    """同步所有账号数据到飞书，包含账号字段"""

    print("🚀 开始同步多账号数据到飞书（包含账号字段）...")

    # 创建飞书客户端
    feishu_client = FeishuClient()

    # 认证
    if not feishu_client.authenticate():
        print("❌ 飞书认证失败")
        return

    print("✅ 飞书认证成功")

    # 连接数据库
    conn = sqlite3.connect('data/wechat_analytics.db')
    cursor = conn.cursor()

    # 获取所有账号的文章数据
    cursor.execute("""
        SELECT title, publish_date, total_read_users, total_read_count,
               total_share_users, total_share_count, follow_after_read,
               delivery_count, message_read_count, first_share_count,
               share_generated_reads, reads_per_share, collect_count,
               original_read_count, avg_read_duration, next_day_share_count,
               like_count, completion_rate, first_share_rate, account_name,
               content_url, content_type
        FROM article_operations
        ORDER BY account_name, total_read_users DESC
    """)

    articles = cursor.fetchall()
    print(f"📊 找到 {len(articles)} 篇文章数据")

    # 按账号分组统计
    account_stats = {}
    for article in articles:
        account_name = article[19]
        if account_name not in account_stats:
            account_stats[account_name] = 0
        account_stats[account_name] += 1

    print("📱 账号分布:")
    for account, count in account_stats.items():
        print(f"  - {account}: {count}篇文章")

    # 创建新的飞书表格
    print("📋 创建飞书表格...")
    result = feishu_client.create_table("多账号运营数据汇总", [])

    if not result.get('success'):
        print(f"❌ 创建表格失败: {result.get('error')}")
        return

    app_token = result['table_token']

    # 设置表格字段（包含账号字段）
    print("🔧 设置表格字段...")
    success = feishu_client.setup_schema(app_token)

    if not success:
        print("❌ 设置字段失败")
        return

    # 获取正确的table_id
    table_id = get_correct_table_id(feishu_client, app_token)
    if not table_id:
        print("❌ 无法获取table_id")
        return

    print(f"✅ 表格创建成功!")
    print(f"📋 飞书表格链接: https://feishu.cn/base/{app_token}")

    # 同步所有文章数据
    success_count = 0
    batch_records = []
    batch_size = 5  # 小批量同步，避免API限制

    for i, row in enumerate(articles, 1):
        try:
            # 计算高级指标
            advanced_metrics = calculate_advanced_metrics(row)

            # 准备记录数据 - 包含账号名称字段
            record_data = {
                "account_name": row[19] or "未知账号",  # 账号名称字段
                "title": row[0] or "",
                "publish_date": row[1] or "",
                "read_count": row[2] or 0,
                "share_count": row[5] or 0,
                "like_count": row[16] or 0,
                "collect_count": row[12] or 0,
                "delivery_rate": min((row[7] / row[2] * 100) if row[2] > 0 else 0, 100),  # 送达率，上限100%
                "completion_rate": (row[17] or 0) * 100,  # 阅读完成率转为百分比
                "first_share_rate": (row[18] or 0) * 100,  # 首次分享率转为百分比
                "first_share_count": row[9] or 0,
                "next_day_share_ratio": advanced_metrics['next_day_share_ratio'],
                "next_day_share_count": advanced_metrics['next_day_share_count'],
                "next_day_like_count": 0,  # 数据中没有次日点赞数
                "article_url": row[20] or "",
                "article_id": f"{row[19] or 'unknown'}_article_{i}",
            }

            batch_records.append(record_data)

            # 批量同步
            if len(batch_records) >= batch_size or i == len(articles):
                print(f"📤 同步第 {i-len(batch_records)+1}-{i} 篇文章...")
                sync_result = feishu_client.bulk_sync(app_token, table_id, batch_records)

                if sync_result.get('success'):
                    success_count += len(batch_records)
                    for j, batch_record in enumerate(batch_records):
                        record_index = i - len(batch_records) + j + 1
                        title_preview = batch_record['title'][:25] + ("..." if len(batch_record['title']) > 25 else "")
                        account_name = batch_record['account_name']
                        print(f"   ✅ [{record_index}/{len(articles)}] [{account_name}] {title_preview}")
                else:
                    for j, batch_record in enumerate(batch_records):
                        record_index = i - len(batch_records) + j + 1
                        title_preview = batch_record['title'][:25] + ("..." if len(batch_record['title']) > 25 else "")
                        account_name = batch_record['account_name']
                        print(f"   ❌ [{record_index}/{len(articles)}] [{account_name}] 同步失败: {title_preview}")
                    if sync_result.get('errors'):
                        print(f"      错误详情: {'; '.join(sync_result['errors'])}")

                batch_records = []

        except Exception as e:
            print(f"❌ [{i}/{len(articles)}] 处理文章时出错: {e}")

    conn.close()

    print(f"""
🎉 多账号数据同步完成！

📊 同步统计:
• 成功同步: {success_count}/{len(articles)} 篇文章
• 成功率: {success_count/len(articles)*100:.1f}%

📱 账号统计:
""")
    for account, count in account_stats.items():
        print(f"• {account}: {count}篇文章")

    print(f"""
📋 飞书表格信息:
• 表格名称: 多账号运营数据汇总
• 访问链接: https://feishu.cn/base/{app_token}

🔍 新增功能:
• ✅ 账号名称字段 - 可按账号筛选和分组
• ✅ 支持多账号数据混合展示
• ✅ 支持飞书内按账号进行数据透视分析

💡 飞书使用建议:
• 使用"账号名称"字段创建筛选器
• 按账号分组查看各账号表现
• 使用数据透视表对比不同账号指标
• 制定基于多账号数据的运营策略
""")

    return app_token

if __name__ == "__main__":
    sync_multi_account_to_feishu()