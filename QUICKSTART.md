# 快速开始指南

## 5分钟快速部署

### 第一步：准备Telegram Bot

1. 打开Telegram，搜索 `@BotFather`
2. 发送 `/newbot`
3. 设置机器人名称和用户名
4. **保存Bot Token**（类似：`123456789:ABCdefGHIjklMNOpqrsTUVwxyz`）
5. 创建一个频道，将机器人添加为管理员
6. 获取频道ID（发送消息后访问：`https://api.telegram.org/bot<TOKEN>/getUpdates`）

### 第二步：上传文件到服务器

```bash
# 在服务器上创建目录
mkdir ~/traffic_monitor
cd ~/traffic_monitor

# 将以下文件上传到此目录：
# - traffic_monitor.py
# - config.json
# - install.sh
# - traffic-monitor.service
```

### 第三步：安装

```bash
chmod +x install.sh
sudo bash install.sh
```

### 第四步：配置

```bash
sudo nano /opt/traffic_monitor/config.json
```

**必须修改的配置：**
```json
{
  "telegram": {
    "bot_token": "你的Bot Token",
    "channel_id": "你的频道ID"
  },
  "qbittorrent": {
    "username": "qBittorrent用户名",
    "password": "qBittorrent密码"
  },
  "traffic": {
    "network_interfaces": ["eth0"]  // 使用 ip link 查看
  }
}
```

### 第五步：启动

```bash
sudo systemctl start traffic-monitor
sudo systemctl status traffic-monitor
```

检查Telegram频道，应该已经收到第一条消息！

### 常用命令

```bash
# 查看日志
sudo tail -f /var/log/traffic_monitor.log

# 重启服务
sudo systemctl restart traffic-monitor

# 开机自启
sudo systemctl enable traffic-monitor
```

## 验证安装

1. ✅ Telegram频道收到消息
2. ✅ qBittorrent速度被正确设置
3. ✅ 日志文件正常记录

完成！系统现在会自动监控流量并智能限速。