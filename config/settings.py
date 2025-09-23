"""
Configuration settings for WeChat Official Account Analytics
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Base directories
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)


class BrowserConfig:
    """Browser and Playwright configuration"""

    # Browser settings
    BROWSER_TYPE = os.getenv("BROWSER_TYPE", "chromium")
    HEADLESS = os.getenv("HEADLESS", "False").lower() == "true"

    # Viewport settings
    VIEWPORT_WIDTH = int(os.getenv("VIEWPORT_WIDTH", "1366"))
    VIEWPORT_HEIGHT = int(os.getenv("VIEWPORT_HEIGHT", "768"))

    # User agent for anti-detection
    USER_AGENT = os.getenv(
        "USER_AGENT",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    # Anti-detection settings
    STEALTH_MODE = os.getenv("STEALTH_MODE", "True").lower() == "true"

    # Timeouts (in milliseconds)
    DEFAULT_TIMEOUT = int(os.getenv("WECHAT_TIMEOUT", "30")) * 1000
    NAVIGATION_TIMEOUT = 60000

    # Browser launch args for anti-detection
    LAUNCH_ARGS = [
        "--no-sandbox",
        "--disable-blink-features=AutomationControlled",
        "--disable-features=VizDisplayCompositor",
        "--disable-dev-shm-usage",
        "--disable-extensions",
        "--disable-plugins",
        "--disable-images",  # Speed up loading
    ]


class WeChatConfig:
    """WeChat specific configuration"""

    # WeChat Web (personal chat)
    LOGIN_URL = os.getenv("WECHAT_LOGIN_URL", "https://wx.qq.com/")

    # WeChat Official Account backend
    MP_LOGIN_URL = os.getenv("WECHAT_MP_LOGIN_URL", "https://mp.weixin.qq.com/")

    # Selectors (may need updates based on WeChat UI changes)
    SELECTORS = {
        # Personal WeChat Web selectors
        "qr_code": ".qrcode img",
        "user_avatar": ".avatar",
        "chat_list": ".chat_list",
        "message_area": ".message_area",
        "input_area": ".input_area",

        # Official Account backend selectors
        "mp_qr_code": ".qrcode",
        "mp_login_qr": ".login_qrcode",
        "mp_user_info": ".account_setting_inner",
        "mp_nickname": ".account_nickname",
        "mp_logout": ".logout",

        # Analytics page selectors
        "mp_statistics": "a[href*='statistics']",
        "mp_article_list": ".appmsg_list",
        "mp_article_item": ".appmsg_item",
        "mp_article_title": ".appmsg_title",
        "mp_article_date": ".appmsg_date",
        "mp_article_read_count": ".appmsg_read_count",
        "mp_article_like_count": ".appmsg_like_count",
        "mp_article_share_count": ".appmsg_share_count",

        # Navigation selectors
        "mp_nav_statistics": "a[href*='/misc/appmsganalysis']",
        "mp_nav_user_analysis": "a[href*='/misc/useranalysis']",
        "mp_content_management": "a[href*='/cgi-bin/appmsg']",
    }


class LoggingConfig:
    """Logging configuration"""

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOGS_DIR = LOGS_DIR  # Make it accessible
    LOG_FILE = LOGS_DIR / os.getenv("LOG_FILE", "app.log")

    # Log format
    LOG_FORMAT = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    )


class DataConfig:
    """Data storage configuration"""

    EXPORT_FORMAT = os.getenv("EXPORT_FORMAT", "csv")
    DATA_DIR = DATA_DIR  # Make it accessible

    # File paths
    ANALYTICS_DATA_FILE = DATA_DIR / "analytics_data.csv"
    USER_DATA_FILE = DATA_DIR / "user_data.json"

    # Data collection settings
    COLLECTION_INTERVAL = 300  # seconds
    MAX_MESSAGE_HISTORY = 1000


class FeishuConfig:
    """Feishu (Lark) integration configuration"""

    # Feishu App credentials
    APP_ID = os.getenv("FEISHU_APP_ID", "")
    APP_SECRET = os.getenv("FEISHU_APP_SECRET", "")

    # Bitable settings
    FOLDER_TOKEN = os.getenv("FEISHU_FOLDER_TOKEN", "")  # Optional: specific folder for tables

    # Sync settings
    AUTO_SYNC = os.getenv("FEISHU_AUTO_SYNC", "True").lower() == "true"
    SYNC_INTERVAL = int(os.getenv("FEISHU_SYNC_INTERVAL", "3600"))  # seconds (default: 1 hour)
    SYNC_BATCH_SIZE = int(os.getenv("FEISHU_SYNC_BATCH_SIZE", "100"))

    # Table naming
    TABLE_NAME_PREFIX = os.getenv("FEISHU_TABLE_PREFIX", "WeChat Analytics")