#!/bin/bash

# WeChat Official Account Multi-Account Analysis Quick Start
# 按照CCMP规范创建的快速启动脚本

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 打印带颜色的消息
print_message() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_header() {
    echo -e "${BLUE}========================================${NC}"
    echo -e "${BLUE}🎬 AI视频号群运营分析系统${NC}"
    echo -e "${BLUE}Multi-Account Analytics System${NC}"
    echo -e "${BLUE}========================================${NC}"
}

# 检查依赖
check_dependencies() {
    print_message "检查依赖环境..."

    if ! command -v python3 &> /dev/null; then
        print_error "Python3 未安装"
        exit 1
    fi

    if [ ! -f "requirements.txt" ]; then
        print_error "requirements.txt 不存在"
        exit 1
    fi

    print_message "依赖检查通过"
}

# 安装依赖
install_dependencies() {
    print_message "安装Python依赖..."
    pip install -r requirements.txt
    print_message "依赖安装完成"
}

# 导入示例数据
import_sample_data() {
    print_message "导入示例数据..."

    if [ -f "weixingongzhonghap.xls" ]; then
        python src/import_wechat_articles.py --file weixingongzhonghap.xls --account "西羊石AI视频" --log-level INFO
        print_message "西羊石AI视频 数据导入完成"

        # 创建第二个账号的示例数据
        if [ ! -f "xiaoshi_sample.xls" ]; then
            cp weixingongzhonghap.xls xiaoshi_sample.xls
        fi
        python src/import_wechat_articles.py --file xiaoshi_sample.xls --account "小石AI智能体" --log-level INFO
        print_message "小石AI智能体 数据导入完成"
    else
        print_warning "示例数据文件 weixingongzhonghap.xls 不存在，跳过数据导入"
    fi
}

# 运行分析
run_analysis() {
    print_message "运行多账号分析..."
    python src/analyze_multi_accounts.py
}

# 启动Web界面
start_web_dashboard() {
    print_message "启动Web仪表盘..."
    print_message "访问地址: http://localhost:8080"
    print_warning "按 Ctrl+C 停止服务"
    python src/web_dashboard.py
}

# 显示帮助
show_help() {
    print_header
    echo ""
    echo "用法: $0 [选项]"
    echo ""
    echo "选项:"
    echo "  setup     - 安装依赖和初始化环境"
    echo "  import    - 导入示例数据"
    echo "  analyze   - 运行分析"
    echo "  web       - 启动Web界面"
    echo "  all       - 执行完整流程 (setup + import + web)"
    echo "  help      - 显示此帮助信息"
    echo ""
    echo "示例:"
    echo "  $0 all         # 完整流程"
    echo "  $0 setup       # 仅安装依赖"
    echo "  $0 web         # 仅启动Web界面"
    echo ""
}

# 主函数
main() {
    case "${1:-help}" in
        "setup")
            print_header
            check_dependencies
            install_dependencies
            print_message "设置完成!"
            ;;
        "import")
            print_header
            import_sample_data
            print_message "数据导入完成!"
            ;;
        "analyze")
            print_header
            run_analysis
            ;;
        "web")
            print_header
            start_web_dashboard
            ;;
        "all")
            print_header
            check_dependencies
            install_dependencies
            import_sample_data
            print_message "启动Web界面..."
            start_web_dashboard
            ;;
        "help"|*)
            show_help
            ;;
    esac
}

main "$@"