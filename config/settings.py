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

    LOGIN_URL = os.getenv("WECHAT_LOGIN_URL", "https://wx.qq.com/")

    # Selectors (may need updates based on WeChat UI changes)
    SELECTORS = {
        "qr_code": ".qrcode img",
        "user_avatar": ".avatar",
        "chat_list": ".chat_list",
        "message_area": ".message_area",
        "input_area": ".input_area",
    }


class LoggingConfig:
    """Logging configuration"""

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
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

    # File paths
    ANALYTICS_DATA_FILE = DATA_DIR / "analytics_data.csv"
    USER_DATA_FILE = DATA_DIR / "user_data.json"

    # Data collection settings
    COLLECTION_INTERVAL = 300  # seconds
    MAX_MESSAGE_HISTORY = 1000