#!/bin/bash
# 流量监控服务安装脚本

set -e

echo "======================================"
echo "流量监控服务安装脚本"
echo "======================================"
echo ""

# 检查是否以root权限运行
if [ "$EUID" -ne 0 ]; then 
    echo "错误: 请使用root权限运行此脚本"
    echo "使用: sudo bash install.sh"
    exit 1
fi

# 检查Python3是否安装
if ! command -v python3 &> /dev/null; then
    echo "错误: 未找到Python3，请先安装Python3"
    exit 1
fi

echo "✓ Python3 已安装: $(python3 --version)"

# 检查pip3是否安装
if ! command -v pip3 &> /dev/null; then
    echo "正在安装pip3..."
    apt-get update
    apt-get install -y python3-pip
fi

echo "✓ pip3 已安装"

# 安装requests库（唯一的第三方依赖）
echo ""
echo "正在安装Python依赖（requests）..."
pip3 install requests

# 创建安装目录
INSTALL_DIR="/opt/traffic_monitor"
echo ""
echo "创建安装目录: $INSTALL_DIR"
mkdir -p "$INSTALL_DIR"

# 复制文件
echo "复制文件..."
cp traffic_monitor.py "$INSTALL_DIR/"
cp config.json "$INSTALL_DIR/"
chmod +x "$INSTALL_DIR/traffic_monitor.py"

# 安装systemd服务
echo ""
echo "安装systemd服务..."
cp traffic-monitor.service /etc/systemd/system/
systemctl daemon-reload

echo ""
echo "======================================"
echo "安装完成！"
echo "======================================"
echo ""
echo "📝 下一步操作:"
echo ""
echo "1. 编辑配置文件:"
echo "   nano $INSTALL_DIR/config.json"
echo ""
echo "   需要配置的内容:"
echo "   - Telegram Bot Token (从 @BotFather 获取)"
echo "   - Telegram Channel ID (频道ID)"
echo "   - qBittorrent Web UI 信息 (地址、端口、用户名、密码)"
echo "   - 网络接口名称 (使用 'ip link' 命令查看)"
echo "   - 服务器最大带宽"
echo ""
echo "2. 启动服务:"
echo "   systemctl start traffic-monitor"
echo ""
echo "3. 查看服务状态:"
echo "   systemctl status traffic-monitor"
echo ""
echo "4. 查看日志:"
echo "   tail -f /var/log/traffic_monitor.log"
echo ""
echo "5. 设置开机自启:"
echo "   systemctl enable traffic-monitor"
echo ""
echo "6. 停止服务:"
echo "   systemctl stop traffic-monitor"
echo ""