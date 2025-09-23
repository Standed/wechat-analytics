# Production Dockerfile for WeChat Analytics System
FROM python:3.9-slim

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    DEBIAN_FRONTEND=noninteractive

# Create app user for security
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Install system dependencies
RUN apt-get update && apt-get install -y \
    # Essential system packages
    wget \
    curl \
    gnupg \
    ca-certificates \
    # Required for Playwright
    libnss3 \
    libnspr4 \
    libatk-bridge2.0-0 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxrandr2 \
    libgbm1 \
    libxss1 \
    libasound2 \
    # Additional dependencies
    fonts-liberation \
    libappindicator3-1 \
    xdg-utils \
    # Process management
    supervisor \
    # Cleanup
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Create application directories
WORKDIR /app
RUN mkdir -p /app/data /app/logs /app/config && \
    chown -R appuser:appuser /app

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers
RUN playwright install chromium && \
    playwright install-deps chromium

# Copy application code
COPY . .

# Copy configuration files
COPY config.yaml /app/config/
COPY docker/supervisor.conf /etc/supervisor/conf.d/wechat-analytics.conf
COPY docker/entrypoint.sh /app/entrypoint.sh

# Make scripts executable
RUN chmod +x /app/entrypoint.sh

# Set proper permissions
RUN chown -R appuser:appuser /app && \
    chmod -R 755 /app

# Create data and log volumes
VOLUME ["/app/data", "/app/logs"]

# Expose ports (if API will be added later)
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import asyncio; from src.wechat_analytics import WeChatAnalytics; \
        analytics = WeChatAnalytics(); \
        result = asyncio.run(analytics.get_status()); \
        exit(0 if result.get('overall_status') in ['healthy', 'warning'] else 1)" || exit 1

# Switch to non-root user
USER appuser

# Set entry point
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["daemon"]