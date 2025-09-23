"""
Main entry point for WeChat Official Account data extraction
"""
import asyncio
import argparse
import sys
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.wechat_mp_scraper import WeChatMPScraper
from src.utils import setup_logging, validate_environment
from config.settings import LoggingConfig, DataConfig


async def main():
    """Main function for MP data extraction"""
    parser = argparse.ArgumentParser(description="WeChat Official Account Data Extractor")

    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run in headless mode (no GUI)"
    )

    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
        help="Login timeout in seconds (default: 120)"
    )

    parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="Number of days to extract article data for (default: 30)"
    )

    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level (default: INFO)"
    )

    parser.add_argument(
        "--test-access",
        action="store_true",
        help="Just test MP backend access without full extraction"
    )

    args = parser.parse_args()

    # Setup environment
    if args.headless:
        import os
        os.environ["HEADLESS"] = "True"

    # Setup enhanced logging
    debug_mode = args.log_level == "DEBUG"
    setup_logging(
        log_level=args.log_level,
        log_file=LoggingConfig.LOG_FILE,
        debug_mode=debug_mode
    )

    # Validate environment
    if not validate_environment():
        print("❌ Environment validation failed. Please check prerequisites.")
        return False

    print("🚀 WeChat Official Account Data Extractor")
    print("=" * 50)

    if args.test_access:
        # Just test access
        print("Testing MP backend access...")
        from src.browser_manager import test_mp_access
        success = await test_mp_access()
        if success:
            print("✅ MP backend access test successful")
            print("Check logs/mp_access_test.png for verification")
        else:
            print("❌ MP backend access test failed")
        return success

    # Full extraction process
    print(f"Configuration:")
    print(f"  - Timeout: {args.timeout} seconds")
    print(f"  - Date range: {args.days} days")
    print(f"  - Headless: {args.headless}")
    print(f"  - Log level: {args.log_level}")
    print()

    try:
        # Run extraction
        scraper = WeChatMPScraper()
        results = await scraper.run_full_extraction(timeout=args.timeout)

        # Display results
        print("\n📊 Extraction Results:")
        print("=" * 30)
        print(f"Overall Success: {'✅' if results['success'] else '❌'}")
        print(f"Login Success: {'✅' if results['login_success'] else '❌'}")
        print(f"Navigation Success: {'✅' if results['navigation_success'] else '❌'}")
        print(f"Articles Extracted: {results['articles_extracted']}")

        if results["account_info"]:
            print(f"Account: {results['account_info']['nickname']}")

        if results["errors"]:
            print(f"\n⚠️  Errors encountered:")
            for error in results["errors"]:
                print(f"  - {error}")

        if results["articles"]:
            print(f"\n📝 Sample Articles:")
            for i, article in enumerate(results["articles"][:5]):  # Show first 5
                title = article.get("title", "No title")[:60]
                reads = article.get("read_count", 0)
                likes = article.get("like_count", 0)
                print(f"  {i+1}. {title}... (reads: {reads}, likes: {likes})")

            # Show data file location
            data_files = list(DataConfig.DATA_DIR.glob("articles_*.json"))
            if data_files:
                latest_file = max(data_files, key=lambda x: x.stat().st_mtime)
                print(f"\n💾 Data saved to: {latest_file}")

        print(f"\n📝 Logs available in: {LoggingConfig.LOG_FILE}")
        return results["success"]

    except KeyboardInterrupt:
        print("\n⏹️  Extraction cancelled by user")
        return False
    except Exception as e:
        print(f"\n❌ Extraction failed: {e}")
        return False


if __name__ == "__main__":
    # Run main function
    success = asyncio.run(main())
    exit(0 if success else 1)