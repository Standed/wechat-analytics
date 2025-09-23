#!/usr/bin/env python3
"""
Ultrathink AI视频号运营分析统一平台
- 单账号深度分析
- 多账号横向对比
- Excel文件上传导入
- 数据管理功能
"""

from flask import Flask, render_template_string, request, jsonify, redirect, url_for, flash
import sqlite3
import pandas as pd
import os
from datetime import datetime
import tempfile
from werkzeug.utils import secure_filename
from pathlib import Path
import sys

# 添加项目根目录到Python路径
sys.path.append(str(Path(__file__).parent.parent))

from src.import_wechat_articles import WeChatArticlesImporter

app = Flask(__name__)
app.secret_key = 'ultrathink_ai_video_analytics_2025'

# 配置上传
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'xls', 'xlsx'}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_available_accounts():
    """获取已导入数据的账号列表"""
    try:
        conn = sqlite3.connect('data/wechat_analytics.db')
        cursor = conn.cursor()
        cursor.execute("SELECT DISTINCT account_name FROM article_operations")
        accounts = [row[0] for row in cursor.fetchall()]
        conn.close()
        return accounts
    except:
        return []

def get_account_data(account_name=None):
    """获取账号数据"""
    conn = sqlite3.connect('data/wechat_analytics.db')
    cursor = conn.cursor()

    base_query = """
        SELECT title, publish_date, total_read_users, total_read_count,
               total_share_users, total_share_count, follow_after_read,
               delivery_count, completion_rate, first_share_rate, content_url
        FROM article_operations
    """

    if account_name:
        cursor.execute(base_query + " WHERE account_name = ? ORDER BY total_read_users DESC", (account_name,))
    else:
        cursor.execute(base_query + " ORDER BY total_read_users DESC")

    articles = cursor.fetchall()
    conn.close()
    return articles

def calculate_metrics(articles):
    """计算账号指标"""
    if not articles:
        return None

    total_reads = sum(article[2] or 0 for article in articles)
    total_shares = sum(article[4] or 0 for article in articles)
    total_follow = sum(article[6] or 0 for article in articles)
    total_delivery = sum(article[7] or 0 for article in articles)

    avg_completion = sum((article[8] or 0) * 100 for article in articles) / len(articles)
    avg_share_rate = sum((article[9] or 0) * 100 for article in articles) / len(articles)

    viral_articles = [a for a in articles if (a[2] or 0) > 1000]
    follow_conversion = (total_follow / total_reads * 100) if total_reads > 0 else 0
    delivery_efficiency = (total_reads / total_delivery * 100) if total_delivery > 0 else 0

    return {
        'total_articles': len(articles),
        'total_reads': total_reads,
        'total_shares': total_shares,
        'avg_reads': round(total_reads / len(articles)),
        'avg_completion': round(avg_completion, 1),
        'avg_share_rate': round(avg_share_rate, 1),
        'follow_conversion': round(follow_conversion, 2),
        'delivery_efficiency': round(delivery_efficiency, 1),
        'viral_count': len(viral_articles),
        'viral_rate': round(len(viral_articles) / len(articles) * 100, 1),
        'articles': articles[:15]
    }

def get_multi_account_comparison():
    """获取多账号对比数据"""
    accounts = get_available_accounts()
    comparison_data = {}

    for account in accounts:
        articles = get_account_data(account)
        metrics = calculate_metrics(articles)
        if metrics:
            comparison_data[account] = metrics

    return comparison_data

# HTML模板
HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>🤖 Ultrathink AI视频号运营分析平台</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }

        .container {
            max-width: 1600px;
            margin: 0 auto;
            background: rgba(255, 255, 255, 0.95);
            backdrop-filter: blur(10px);
            border-radius: 20px;
            padding: 30px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
        }

        .header {
            text-align: center;
            margin-bottom: 30px;
            padding-bottom: 20px;
            border-bottom: 3px solid #667eea;
        }

        .header h1 {
            color: #2c3e50;
            font-size: 2.5em;
            margin-bottom: 10px;
            background: linear-gradient(45deg, #667eea, #764ba2);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .nav-tabs {
            display: flex;
            justify-content: center;
            gap: 10px;
            margin-bottom: 30px;
            flex-wrap: wrap;
        }

        .nav-tab {
            padding: 12px 25px;
            border: none;
            background: #f8f9fa;
            border-radius: 8px;
            cursor: pointer;
            font-size: 1em;
            transition: all 0.3s ease;
            border: 2px solid #e9ecef;
        }

        .nav-tab.active {
            background: linear-gradient(135deg, #667eea, #764ba2);
            color: white;
            border-color: #667eea;
        }

        .nav-tab:hover {
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
        }

        .tab-content {
            display: none;
        }

        .tab-content.active {
            display: block;
        }

        .upload-section {
            background: linear-gradient(135deg, #28a745, #20c997);
            color: white;
            padding: 30px;
            border-radius: 15px;
            margin-bottom: 30px;
            text-align: center;
        }

        .upload-area {
            background: rgba(255,255,255,0.1);
            border: 2px dashed rgba(255,255,255,0.5);
            border-radius: 10px;
            padding: 30px;
            margin: 20px 0;
            cursor: pointer;
            transition: all 0.3s ease;
        }

        .upload-area:hover {
            background: rgba(255,255,255,0.2);
            border-color: rgba(255,255,255,0.8);
        }

        .upload-area.dragover {
            background: rgba(255,255,255,0.3);
            border-color: white;
        }

        .file-input {
            display: none;
        }

        .upload-btn {
            background: white;
            color: #28a745;
            padding: 12px 25px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-size: 1em;
            font-weight: 600;
            margin: 10px;
            transition: all 0.3s ease;
        }

        .upload-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(0,0,0,0.2);
        }

        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 25px;
            margin-bottom: 30px;
        }

        .stat-card {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 25px;
            border-radius: 15px;
            text-align: center;
            transition: transform 0.3s ease;
            box-shadow: 0 10px 30px rgba(102, 126, 234, 0.3);
        }

        .stat-card:hover {
            transform: translateY(-5px);
        }

        .stat-card .icon {
            font-size: 2.5em;
            margin-bottom: 10px;
            display: block;
        }

        .stat-card h3 {
            margin: 10px 0;
            font-size: 1.1em;
            opacity: 0.9;
        }

        .stat-card .value {
            font-size: 2.2em;
            font-weight: bold;
            margin: 15px 0;
        }

        .comparison-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(350px, 1fr));
            gap: 25px;
            margin-bottom: 30px;
        }

        .account-card {
            background: white;
            border-radius: 15px;
            padding: 25px;
            box-shadow: 0 5px 20px rgba(0,0,0,0.08);
            border-left: 5px solid #667eea;
        }

        .account-name {
            font-size: 1.3em;
            font-weight: bold;
            color: #2c3e50;
            margin-bottom: 15px;
        }

        .metrics-row {
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 15px;
            margin-bottom: 15px;
        }

        .metric {
            background: #f8f9fa;
            padding: 12px;
            border-radius: 8px;
            text-align: center;
        }

        .metric-value {
            font-size: 1.4em;
            font-weight: bold;
            color: #667eea;
        }

        .metric-label {
            font-size: 0.9em;
            color: #666;
            margin-top: 5px;
        }

        .data-table {
            width: 100%;
            border-collapse: collapse;
            background: white;
            border-radius: 10px;
            overflow: hidden;
            box-shadow: 0 5px 15px rgba(0,0,0,0.08);
            margin: 20px 0;
        }

        .data-table th {
            background: linear-gradient(135deg, #667eea, #764ba2);
            color: white;
            padding: 15px 10px;
            text-align: left;
            font-weight: 600;
        }

        .data-table td {
            padding: 12px 10px;
            border-bottom: 1px solid #f0f0f0;
        }

        .data-table tr:hover {
            background: #f8f9fa;
        }

        .champion-badge {
            background: #ffd700;
            color: #333;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 0.8em;
            font-weight: bold;
            margin-left: 5px;
        }

        .alert {
            padding: 15px;
            border-radius: 8px;
            margin: 15px 0;
        }

        .alert-success {
            background: #d4edda;
            color: #155724;
            border: 1px solid #c3e6cb;
        }

        .alert-error {
            background: #f8d7da;
            color: #721c24;
            border: 1px solid #f5c6cb;
        }

        .alert-info {
            background: #d1ecf1;
            color: #0c5460;
            border: 1px solid #bee5eb;
        }

        .no-data-message {
            text-align: center;
            padding: 50px;
            color: #666;
            background: #f8f9fa;
            border-radius: 10px;
            margin: 20px 0;
        }

        .footer {
            text-align: center;
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #e9ecef;
            color: #7f8c8d;
        }

        @media (max-width: 768px) {
            .container {
                padding: 20px;
            }

            .stats-grid, .comparison-grid {
                grid-template-columns: 1fr;
            }

            .metrics-row {
                grid-template-columns: 1fr;
            }

            .nav-tabs {
                flex-direction: column;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🤖 Ultrathink AI视频号运营分析平台</h1>
            <p>专业数据分析 · 多账号对比 · 智能运营洞察</p>
        </div>

        <!-- Flash Messages -->
        {% with messages = get_flashed_messages(with_categories=true) %}
            {% if messages %}
                {% for category, message in messages %}
                <div class="alert alert-{{ 'success' if category == 'success' else 'error' if category == 'error' else 'info' }}">
                    {{ message }}
                </div>
                {% endfor %}
            {% endif %}
        {% endwith %}

        <!-- Navigation Tabs -->
        <div class="nav-tabs">
            <button class="nav-tab active" onclick="showTab('upload')">📤 数据管理</button>
            <button class="nav-tab" onclick="showTab('overview')">📊 运营总览</button>
            <button class="nav-tab" onclick="showTab('comparison')">🔄 多账号对比</button>
            {% for account in accounts %}
            <button class="nav-tab" onclick="showTab('account-{{ loop.index0 }}')">📱 {{ account }}</button>
            {% endfor %}
        </div>

        <!-- Upload Tab -->
        <div id="upload-tab" class="tab-content active">
            <div class="upload-section">
                <h2>📤 导入账号数据</h2>
                <p>支持微信公众号后台导出的Excel文件 (.xls, .xlsx)</p>

                <form action="/upload" method="post" enctype="multipart/form-data" id="upload-form">
                    <div class="upload-area" onclick="document.getElementById('file-input').click()">
                        <h3>📁 点击选择文件或拖拽到此处</h3>
                        <p>支持格式: Excel (.xls, .xlsx)</p>
                        <p>建议命名: 账号名_sample.xls</p>
                        <input type="file" id="file-input" class="file-input" name="file" accept=".xls,.xlsx" onchange="handleFileSelect(this)">
                    </div>

                    <div style="margin: 20px 0;">
                        <label for="account-name" style="display: block; margin-bottom: 10px;">账号名称:</label>
                        <input type="text" id="account-name" name="account_name" placeholder="例如: 西羊石AI视频"
                               style="padding: 10px; border: 1px solid #ddd; border-radius: 5px; width: 200px;">
                    </div>

                    <button type="submit" class="upload-btn">🚀 开始导入</button>
                </form>

                <div style="margin-top: 30px; padding-top: 20px; border-top: 1px solid rgba(255,255,255,0.3);">
                    <h3>📋 当前已导入账号</h3>
                    {% if accounts %}
                        {% for account in accounts %}
                        <span style="background: rgba(255,255,255,0.2); padding: 5px 10px; border-radius: 15px; margin: 5px; display: inline-block;">
                            📱 {{ account }}
                        </span>
                        {% endfor %}
                    {% else %}
                        <p>暂无数据，请先上传Excel文件</p>
                    {% endif %}
                </div>
            </div>
        </div>

        <!-- Overview Tab -->
        <div id="overview-tab" class="tab-content">
            {% if accounts %}
                <h2>📊 运营数据总览</h2>
                <div class="stats-grid">
                    <div class="stat-card">
                        <span class="icon">📱</span>
                        <h3>账号总数</h3>
                        <div class="value">{{ accounts|length }}</div>
                    </div>
                    <div class="stat-card">
                        <span class="icon">📚</span>
                        <h3>文章总数</h3>
                        <div class="value">{{ summary.total_articles or 0 }}</div>
                    </div>
                    <div class="stat-card">
                        <span class="icon">👁️</span>
                        <h3>总阅读量</h3>
                        <div class="value">{{ '{:,}'.format(summary.total_reads or 0) }}</div>
                    </div>
                    <div class="stat-card">
                        <span class="icon">🔥</span>
                        <h3>爆款文章</h3>
                        <div class="value">{{ summary.total_viral or 0 }}</div>
                    </div>
                </div>

                <h3>🏆 各账号核心指标</h3>
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>账号名称</th>
                            <th>文章数</th>
                            <th>总阅读量</th>
                            <th>平均阅读</th>
                            <th>完成率</th>
                            <th>分享率</th>
                            <th>爆款率</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for account, metrics in comparison_data.items() %}
                        <tr>
                            <td><strong>{{ account }}</strong></td>
                            <td>{{ metrics.total_articles }}</td>
                            <td>{{ '{:,}'.format(metrics.total_reads) }}</td>
                            <td>{{ '{:,}'.format(metrics.avg_reads) }}
                                {% if metrics.avg_reads == best_metrics.avg_reads %}
                                <span class="champion-badge">👑</span>
                                {% endif %}
                            </td>
                            <td>{{ metrics.avg_completion }}%
                                {% if metrics.avg_completion == best_metrics.avg_completion %}
                                <span class="champion-badge">👑</span>
                                {% endif %}
                            </td>
                            <td>{{ metrics.avg_share_rate }}%
                                {% if metrics.avg_share_rate == best_metrics.avg_share_rate %}
                                <span class="champion-badge">👑</span>
                                {% endif %}
                            </td>
                            <td>{{ metrics.viral_rate }}%
                                {% if metrics.viral_rate == best_metrics.viral_rate %}
                                <span class="champion-badge">👑</span>
                                {% endif %}
                            </td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            {% else %}
                <div class="no-data-message">
                    <h3>📤 暂无数据</h3>
                    <p>请先在"数据管理"标签页上传Excel文件</p>
                </div>
            {% endif %}
        </div>

        <!-- Comparison Tab -->
        <div id="comparison-tab" class="tab-content">
            {% if accounts|length > 1 %}
                <h2>🔄 多账号横向对比</h2>
                <div class="comparison-grid">
                    {% for account, metrics in comparison_data.items() %}
                    <div class="account-card">
                        <div class="account-name">{{ account }}</div>
                        <div class="metrics-row">
                            <div class="metric">
                                <div class="metric-value">{{ metrics.total_articles }}</div>
                                <div class="metric-label">文章数</div>
                            </div>
                            <div class="metric">
                                <div class="metric-value">{{ '{:,}'.format(metrics.avg_reads) }}</div>
                                <div class="metric-label">平均阅读</div>
                            </div>
                        </div>
                        <div class="metrics-row">
                            <div class="metric">
                                <div class="metric-value">{{ metrics.avg_completion }}%</div>
                                <div class="metric-label">完成率</div>
                            </div>
                            <div class="metric">
                                <div class="metric-value">{{ metrics.viral_rate }}%</div>
                                <div class="metric-label">爆款率</div>
                            </div>
                        </div>
                    </div>
                    {% endfor %}
                </div>
            {% else %}
                <div class="no-data-message">
                    <h3>🔄 多账号对比功能</h3>
                    <p>当前只有 {{ accounts|length }} 个账号数据</p>
                    <p>上传更多账号数据解锁横向对比功能！</p>
                </div>
            {% endif %}
        </div>

        <!-- Individual Account Tabs -->
        {% for account in accounts %}
        <div id="account-{{ loop.index0 }}-tab" class="tab-content">
            {% set metrics = comparison_data[account] %}
            <h2>📱 {{ account }} 详细分析</h2>

            <div class="stats-grid">
                <div class="stat-card">
                    <span class="icon">📚</span>
                    <h3>总文章数</h3>
                    <div class="value">{{ metrics.total_articles }}</div>
                </div>
                <div class="stat-card">
                    <span class="icon">👁️</span>
                    <h3>总阅读量</h3>
                    <div class="value">{{ '{:,}'.format(metrics.total_reads) }}</div>
                </div>
                <div class="stat-card">
                    <span class="icon">📈</span>
                    <h3>平均完成率</h3>
                    <div class="value">{{ metrics.avg_completion }}%</div>
                </div>
                <div class="stat-card">
                    <span class="icon">🔄</span>
                    <h3>平均分享率</h3>
                    <div class="value">{{ metrics.avg_share_rate }}%</div>
                </div>
                <div class="stat-card">
                    <span class="icon">🎯</span>
                    <h3>关注转化率</h3>
                    <div class="value">{{ metrics.follow_conversion }}%</div>
                </div>
                <div class="stat-card">
                    <span class="icon">🔥</span>
                    <h3>爆款文章</h3>
                    <div class="value">{{ metrics.viral_count }}</div>
                </div>
            </div>

            <h3>🏆 TOP文章表现</h3>
            <table class="data-table">
                <thead>
                    <tr>
                        <th>排名</th>
                        <th>文章标题</th>
                        <th>发布日期</th>
                        <th>阅读量</th>
                        <th>完成率</th>
                        <th>分享率</th>
                    </tr>
                </thead>
                <tbody>
                    {% for article in metrics.articles %}
                    <tr>
                        <td><strong>#{{ loop.index }}</strong></td>
                        <td>{{ article[0][:60] }}{% if article[0]|length > 60 %}...{% endif %}</td>
                        <td>{{ article[1] }}</td>
                        <td>{{ '{:,}'.format(article[2] or 0) }}</td>
                        <td>{{ '{:.1f}'.format((article[8] or 0) * 100) }}%</td>
                        <td>{{ '{:.1f}'.format((article[9] or 0) * 100) }}%</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
        {% endfor %}

        <div class="footer">
            <p>🔗 飞书同步: <a href="https://feishu.cn/base/ELWZb6lp3aBmGesB8VwcXEfYn7b" target="_blank">查看在线表格</a></p>
            <p>🕒 最后更新: {{ update_time }} | 🤖 Ultrathink AI运营分析平台</p>
        </div>
    </div>

    <script>
        function showTab(tabName) {
            // Hide all tab contents
            document.querySelectorAll('.tab-content').forEach(content => {
                content.classList.remove('active');
            });

            // Remove active class from all nav tabs
            document.querySelectorAll('.nav-tab').forEach(tab => {
                tab.classList.remove('active');
            });

            // Show selected tab content
            document.getElementById(tabName + '-tab').classList.add('active');

            // Add active class to clicked nav tab
            event.target.classList.add('active');
        }

        function handleFileSelect(input) {
            if (input.files && input.files[0]) {
                const file = input.files[0];
                const fileName = file.name;

                // Auto-fill account name based on filename
                const accountNameInput = document.getElementById('account-name');
                if (fileName.includes('xiyang')) {
                    accountNameInput.value = '西羊石AI视频';
                } else if (fileName.includes('yangyang')) {
                    accountNameInput.value = '羊羊AI视频';
                } else if (fileName.includes('xiaoshi')) {
                    accountNameInput.value = '小石的AI智能体工坊';
                } else {
                    // Extract name from filename
                    const baseName = fileName.replace(/\.(xls|xlsx)$/i, '').replace(/_sample$/i, '');
                    accountNameInput.value = baseName;
                }

                // Update upload area text
                document.querySelector('.upload-area h3').textContent = `📁 已选择: ${fileName}`;
            }
        }

        // Drag and drop functionality
        const uploadArea = document.querySelector('.upload-area');
        const fileInput = document.getElementById('file-input');

        uploadArea.addEventListener('dragover', (e) => {
            e.preventDefault();
            uploadArea.classList.add('dragover');
        });

        uploadArea.addEventListener('dragleave', () => {
            uploadArea.classList.remove('dragover');
        });

        uploadArea.addEventListener('drop', (e) => {
            e.preventDefault();
            uploadArea.classList.remove('dragover');

            const files = e.dataTransfer.files;
            if (files.length > 0) {
                fileInput.files = files;
                handleFileSelect(fileInput);
            }
        });
    </script>
</body>
</html>
'''

@app.route('/')
def dashboard():
    accounts = get_available_accounts()
    comparison_data = get_multi_account_comparison()

    # 计算总览数据
    summary = {
        'total_articles': sum(m['total_articles'] for m in comparison_data.values()),
        'total_reads': sum(m['total_reads'] for m in comparison_data.values()),
        'total_viral': sum(m['viral_count'] for m in comparison_data.values())
    }

    # 计算最佳指标
    best_metrics = {}
    if comparison_data:
        all_metrics = list(comparison_data.values())
        best_metrics = {
            'avg_reads': max(m['avg_reads'] for m in all_metrics),
            'avg_completion': max(m['avg_completion'] for m in all_metrics),
            'avg_share_rate': max(m['avg_share_rate'] for m in all_metrics),
            'viral_rate': max(m['viral_rate'] for m in all_metrics)
        }

    return render_template_string(HTML_TEMPLATE,
                                accounts=accounts,
                                comparison_data=comparison_data,
                                summary=summary,
                                best_metrics=best_metrics,
                                update_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        flash('没有选择文件', 'error')
        return redirect(url_for('dashboard'))

    file = request.files['file']
    account_name = request.form.get('account_name', '').strip()

    if file.filename == '':
        flash('没有选择文件', 'error')
        return redirect(url_for('dashboard'))

    if not account_name:
        flash('请输入账号名称', 'error')
        return redirect(url_for('dashboard'))

    if file and allowed_file(file.filename):
        try:
            # 保存文件到临时目录
            filename = secure_filename(file.filename)
            temp_dir = tempfile.mkdtemp()
            file_path = os.path.join(temp_dir, filename)
            file.save(file_path)

            # 导入数据
            importer = WeChatArticlesImporter(account_name=account_name)
            result = importer.process_file(file_path)

            # 清理临时文件
            os.remove(file_path)
            os.rmdir(temp_dir)

            if result and result.get('success'):
                save_result = result['save_result']
                flash(f'✅ 成功导入 {account_name} 的数据！新增{save_result["inserted"]}篇，更新{save_result["updated"]}篇', 'success')
            else:
                flash('❌ 数据导入失败，请检查Excel文件格式', 'error')

        except Exception as e:
            flash(f'❌ 导入过程出错: {str(e)}', 'error')

    else:
        flash('❌ 不支持的文件格式，请上传 .xls 或 .xlsx 文件', 'error')

    return redirect(url_for('dashboard'))

@app.route('/api/accounts')
def api_accounts():
    """API: 获取所有账号数据"""
    return jsonify(get_multi_account_comparison())

@app.route('/api/account/<account_name>')
def api_account(account_name):
    """API: 获取特定账号数据"""
    articles = get_account_data(account_name)
    metrics = calculate_metrics(articles)
    return jsonify(metrics) if metrics else jsonify({"error": "Account not found"})

if __name__ == '__main__':
    print("🤖 启动 Ultrathink AI视频号运营分析统一平台")
    print("📊 功能: 数据上传 + 单账号分析 + 多账号对比")
    print("🌐 访问地址: http://localhost:8888")
    print("📤 支持上传: Excel (.xls, .xlsx)")
    print("📱 当前账号:", ', '.join(get_available_accounts() or ['无']))
    print("⚡ 按 Ctrl+C 停止服务")
    app.run(debug=True, host='0.0.0.0', port=8888)