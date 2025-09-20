"""
Pytest configuration and fixtures
"""
import pytest
import asyncio
from pathlib import Path

# Setup test event loop
@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def test_data_dir():
    """Provide test data directory"""
    test_dir = Path(__file__).parent / "test_data"
    test_dir.mkdir(exist_ok=True)
    return test_dir


@pytest.fixture
def mock_env_vars(monkeypatch):
    """Set up mock environment variables for testing"""
    test_env = {
        "HEADLESS": "True",  # Run headless in tests
        "BROWSER_TYPE": "chromium",
        "WECHAT_TIMEOUT": "10",  # Shorter timeout for tests
        "LOG_LEVEL": "DEBUG",
    }

    for key, value in test_env.items():
        monkeypatch.setenv(key, value)

    return test_env