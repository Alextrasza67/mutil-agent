#!/bin/bash
# Multi-Agent SE 演示脚本
# 演示一个完整的小型项目流程

set -e

echo "========================================"
echo "Multi-Agent SE 演示: 用户管理系统"
echo "========================================"

PROJECT_ID="demo_user_system_$(date +%s)"
REQUIREMENT="开发一个企业用户管理系统，包含：用户CRUD、部门架构、角色权限、登录鉴权。前端React，后端Java Spring Boot。"

echo ""
echo "📋 项目信息"
echo "  项目ID: $PROJECT_ID"
echo "  需求: $REQUIREMENT"
echo ""

# 检查Ollama
if ! command -v ollama &> /dev/null; then
    echo "⚠️  Ollama未安装，请先安装: curl -fsSL https://ollama.com/install.sh | sh"
    exit 1
fi

# 检查模型
echo "🔍 检查本地模型..."
MODELS=$(ollama list 2>/dev/null || echo "")
if ! echo "$MODELS" | grep -q "deepseek-r1"; then
    echo "  正在拉取 deepseek-r1:8b (首次需要几分钟)..."
    ollama pull deepseek-r1:8b
fi

if ! echo "$MODELS" | grep -q "qwen2.5-coder"; then
    echo "  正在拉取 qwen2.5-coder:14b (首次需要几分钟)..."
    ollama pull qwen2.5-coder:14b
fi

echo "✅ 模型准备完成"
echo ""

# 执行全流程
echo "🚀 启动全流程..."
python main.py --project "$PROJECT_ID" --requirement "$REQUIREMENT" --phase all

echo ""
echo "========================================"
echo "演示完成!"
echo "========================================"
echo ""
echo "查看产出物:"
echo "  ls projects/$PROJECT_ID/"
echo ""
echo "查看Git提交历史:"
echo "  cd projects && git log --oneline"
