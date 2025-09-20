#!/bin/bash

echo "🚀 Creating GitHub repository..."

# Create repository on GitHub
gh repo create wechat-analytics \
  --description "微信公众号数据分析系统 - WeChat Official Account Analytics System" \
  --public \
  --clone=false

# Add remote origin
git remote add origin https://github.com/$(gh api user --jq .login)/wechat-analytics.git

# Push to GitHub
git branch -M main
git push -u origin main

echo "✅ Repository created and pushed to GitHub!"
echo "🔗 Repository URL: https://github.com/$(gh api user --jq .login)/wechat-analytics"

echo ""
echo "Next step: Run epic sync"
echo "/pm:epic-sync official-account-analytics"