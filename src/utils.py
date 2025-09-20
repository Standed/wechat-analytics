"""
Utility functions for WeChat automation
"""
import asyncio
import json
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime

from loguru import logger


def setup_logging(log_level: str = "INFO", log_file: Optional[Path] = None) -> None:
    """Configure logging with loguru"""
    logger.remove()  # Remove default handler

    # Console logging
    logger.add(
        sink=lambda msg: print(msg, end=""),
        level=log_level,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
        colorize=True,
    )

    # File logging
    if log_file:
        log_file.parent.mkdir(exist_ok=True)
        logger.add(
            sink=str(log_file),
            level=log_level,
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
            rotation="10 MB",
            retention="7 days",
        )

    logger.info(f"Logging configured - Level: {log_level}")


def save_data_to_json(data: Dict[str, Any], filepath: Path) -> bool:
    """Save data to JSON file"""
    try:
        filepath.parent.mkdir(exist_ok=True)

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)

        logger.info(f"Data saved to {filepath}")
        return True

    except Exception as e:
        logger.error(f"Failed to save data to {filepath}: {e}")
        return False


def load_data_from_json(filepath: Path) -> Optional[Dict[str, Any]]:
    """Load data from JSON file"""
    try:
        if not filepath.exists():
            logger.warning(f"File not found: {filepath}")
            return None

        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        logger.info(f"Data loaded from {filepath}")
        return data

    except Exception as e:
        logger.error(f"Failed to load data from {filepath}: {e}")
        return None


def get_timestamp() -> str:
    """Get current timestamp as string"""
    return datetime.now().isoformat()


def check_prerequisites() -> Dict[str, bool]:
    """Check if all prerequisites are met"""
    checks = {}

    # Check Python version
    import sys
    py_version = sys.version_info
    checks["python_version"] = py_version >= (3, 9)

    # Check if Playwright is available
    try:
        import playwright
        checks["playwright_available"] = True
    except ImportError:
        checks["playwright_available"] = False

    # Check if required directories exist
    base_dir = Path(__file__).parent.parent
    checks["data_dir"] = (base_dir / "data").exists()
    checks["logs_dir"] = (base_dir / "logs").exists()
    checks["config_dir"] = (base_dir / "config").exists()

    # Check if .env.example exists
    checks["env_example"] = (base_dir / ".env.example").exists()

    return checks


def validate_environment() -> bool:
    """Validate that environment is properly set up"""
    checks = check_prerequisites()

    logger.info("Environment validation:")
    all_passed = True

    for check, passed in checks.items():
        status = "✓" if passed else "✗"
        logger.info(f"  {status} {check}: {'PASS' if passed else 'FAIL'}")
        if not passed:
            all_passed = False

    if all_passed:
        logger.info("✓ All environment checks passed")
    else:
        logger.error("✗ Some environment checks failed")

    return all_passed


async def retry_async(func, max_retries: int = 3, delay: float = 1.0, *args, **kwargs):
    """Retry an async function with exponential backoff"""
    for attempt in range(max_retries):
        try:
            return await func(*args, **kwargs)
        except Exception as e:
            if attempt == max_retries - 1:
                logger.error(f"Function {func.__name__} failed after {max_retries} attempts: {e}")
                raise
            else:
                wait_time = delay * (2 ** attempt)
                logger.warning(f"Attempt {attempt + 1} failed: {e}. Retrying in {wait_time}s...")
                await asyncio.sleep(wait_time)


def format_file_size(size_bytes: int) -> str:
    """Format file size in human readable format"""
    if size_bytes == 0:
        return "0 B"

    size_names = ["B", "KB", "MB", "GB"]
    import math
    i = int(math.floor(math.log(size_bytes, 1024)))
    p = math.pow(1024, i)
    s = round(size_bytes / p, 2)
    return f"{s} {size_names[i]}"