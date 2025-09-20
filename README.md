# WeChat Official Account Analytics

WeChat 公众号数据分析工具，使用 Playwright 进行浏览器自动化，实现公众号数据的自动收集和分析。

## 功能特性

- 🚀 基于 Playwright 的反检测浏览器自动化
- 📊 微信公众号数据自动收集
- 📈 数据分析和可视化
- 🔒 隐蔽性好，模拟真实用户行为
- 📝 完整的日志记录和错误处理

## 环境要求

- Python 3.9+
- 网络访问权限（能够访问 wx.qq.com）
- 足够的磁盘空间存储浏览器和数据

## 快速开始

### 1. 环境设置

```bash
# 克隆项目
git clone <repository-url>
cd WeChatOfficialAccount

# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# 或
venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt

# 安装 Playwright 浏览器
playwright install chromium
```

### 2. 配置设置

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑配置文件
nano .env
```

主要配置项：
- `HEADLESS`: 是否无头模式运行 (True/False)
- `WECHAT_LOGIN_URL`: 微信网页版地址
- `USER_AGENT`: 浏览器用户代理
- `STEALTH_MODE`: 反检测模式

### 3. 运行基础测试

```bash
# 验证环境
python src/utils.py

# 运行基础测试
pytest tests/test_basic_browser.py -v

# 手动验证 (会打开浏览器窗口)
pytest -m manual tests/test_basic_browser.py::test_full_wechat_access_manual -v
```

### 4. 基础使用

```python
import asyncio
from src.browser_manager import BrowserManager

async def main():
    async with BrowserManager() as browser:
        # 导航到微信网页版
        success = await browser.navigate_to_wechat()
        if success:
            print("成功访问微信网页版!")

            # 等待用户扫码登录 (可选)
            login_success = await browser.wait_for_login(timeout=60)
            if login_success:
                print("登录成功!")

if __name__ == "__main__":
    asyncio.run(main())
```

## 项目结构

```
WeChatOfficialAccount/
├── README.md              # 项目说明
├── requirements.txt       # Python 依赖
├── .env.example          # 环境变量模板
├── .gitignore           # Git 忽略文件
│
├── config/              # 配置文件
│   ├── __init__.py
│   └── settings.py      # 主配置文件
│
├── src/                 # 源代码
│   ├── __init__.py
│   ├── browser_manager.py  # 浏览器管理器
│   └── utils.py         # 工具函数
│
├── tests/               # 测试文件
│   ├── __init__.py
│   ├── conftest.py      # pytest 配置
│   └── test_basic_browser.py  # 基础测试
│
├── data/                # 数据存储目录
├── logs/                # 日志文件目录
└── .claude/             # 项目管理文件
```

## 反检测特性

本项目实现了多种反检测措施：

1. **User Agent 伪装**: 使用真实浏览器的 User Agent
2. **属性隐藏**: 隐藏 `navigator.webdriver` 等自动化标识
3. **插件模拟**: 模拟真实浏览器的插件列表
4. **视窗设置**: 使用常见的浏览器视窗尺寸
5. **启动参数**: 禁用自动化控制特征

## 配置说明

### 浏览器配置

- `BROWSER_TYPE`: 浏览器类型 (chromium/firefox/webkit)
- `HEADLESS`: 无头模式 (True/False)
- `VIEWPORT_WIDTH/HEIGHT`: 浏览器视窗尺寸
- `USER_AGENT`: 用户代理字符串

### 微信配置

- `WECHAT_LOGIN_URL`: 微信网页版地址
- `WECHAT_TIMEOUT`: 操作超时时间

### 日志配置

- `LOG_LEVEL`: 日志级别 (DEBUG/INFO/WARNING/ERROR)
- `LOG_FILE`: 日志文件路径

## 测试

```bash
# 运行所有测试
pytest tests/ -v

# 运行特定测试
pytest tests/test_basic_browser.py::TestBrowserSetup::test_browser_manager_initialization -v

# 运行需要手动验证的测试
pytest -m manual tests/ -v

# 查看测试覆盖率
pytest --cov=src tests/
```

## 故障排除

### 常见问题

1. **Playwright 浏览器下载失败**
   ```bash
   # 手动安装浏览器
   playwright install chromium --force
   ```

2. **权限错误**
   ```bash
   # 确保虚拟环境激活
   source venv/bin/activate

   # 检查文件权限
   chmod +x venv/bin/activate
   ```

3. **网络连接问题**
   - 确保能够访问 wx.qq.com
   - 检查防火墙设置
   - 尝试更换网络环境

4. **微信页面加载失败**
   - 检查 User Agent 设置
   - 尝试关闭反检测模式
   - 清除浏览器缓存

### 调试技巧

1. **启用详细日志**
   ```python
   from src.utils import setup_logging
   setup_logging(log_level="DEBUG")
   ```

2. **截图调试**
   ```python
   screenshot = await browser.take_screenshot()
   print(f"截图保存在: {screenshot}")
   ```

3. **非无头模式**
   ```bash
   # 在 .env 中设置
   HEADLESS=False
   ```

## 开发指南

### 代码规范

- 使用 Python 类型提示
- 遵循 PEP 8 代码风格
- 编写全面的测试用例
- 添加详细的文档字符串

### 贡献代码

1. Fork 项目
2. 创建功能分支
3. 提交代码更改
4. 运行测试确保通过
5. 提交 Pull Request

## 许可证

本项目仅供学习和研究使用，请遵守相关法律法规和微信使用条款。

## 注意事项

- 🚨 请遵守微信使用条款和服务协议
- 🚨 不要过于频繁地请求，避免被检测
- 🚨 建议在测试环境中先验证功能
- 🚨 请注意保护个人隐私和数据安全

## 下一步计划

- [ ] 实现微信公众号列表获取
- [ ] 添加消息内容分析功能
- [ ] 实现数据可视化界面
- [ ] 优化反检测策略
- [ ] 添加更多测试用例