#!/usr/bin/env python3
"""
网络流量监控和qBittorrent自动限速脚本
监控过去24小时的流量，在接近限制时自动降低qBittorrent速度
通过Telegram机器人发送实时更新
"""

import json
import time
import sys
import os
from datetime import datetime, timedelta
from collections import deque
import requests
from pathlib import Path


class NetworkTrafficMonitor:
    """网络流量监控类"""
    
    def __init__(self, config_path='config.json'):
        self.config = self.load_config(config_path)
        self.traffic_history = deque(maxlen=1440)  # 24小时 * 60分钟
        self.telegram_message_id = None
        self.qb_cookie = None
        self.last_network_stats = {}
        self.is_throttled = False
        
    def load_config(self, config_path):
        """加载配置文件"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"错误: 配置文件 {config_path} 不存在")
            sys.exit(1)
        except json.JSONDecodeError:
            print(f"错误: 配置文件 {config_path} 格式错误")
            sys.exit(1)
    
    def get_network_stats(self):
        """获取当前网络统计信息（从/proc/net/dev读取）"""
        stats = {}
        try:
            with open('/proc/net/dev', 'r') as f:
                lines = f.readlines()
                
            for line in lines[2:]:  # 跳过头两行
                if ':' not in line:
                    continue
                    
                interface, data = line.split(':')
                interface = interface.strip()
                
                # 检查是否是我们要监控的接口
                if interface in self.config['traffic']['network_interfaces']:
                    values = data.split()
                    rx_bytes = int(values[0])  # 接收字节数
                    tx_bytes = int(values[8])  # 发送字节数
                    stats[interface] = {
                        'rx_bytes': rx_bytes,
                        'tx_bytes': tx_bytes
                    }
            
            return stats
        except Exception as e:
            print(f"读取网络统计信息失败: {e}")
            return {}
    
    def calculate_traffic_delta(self, current_stats):
        """计算流量增量"""
        delta = {'rx': 0, 'tx': 0}
        
        if not self.last_network_stats:
            self.last_network_stats = current_stats
            return delta
        
        for interface, current in current_stats.items():
            if interface in self.last_network_stats:
                last = self.last_network_stats[interface]
                # 处理计数器溢出（重启等情况）
                rx_delta = current['rx_bytes'] - last['rx_bytes']
                tx_delta = current['tx_bytes'] - last['tx_bytes']
                
                if rx_delta >= 0:
                    delta['rx'] += rx_delta
                if tx_delta >= 0:
                    delta['tx'] += tx_delta
        
        self.last_network_stats = current_stats
        return delta
    
    def record_traffic(self):
        """记录当前流量"""
        current_stats = self.get_network_stats()
        delta = self.calculate_traffic_delta(current_stats)
        
        traffic_record = {
            'timestamp': datetime.now(),
            'rx_bytes': delta['rx'],
            'tx_bytes': delta['tx'],
            'total_bytes': delta['rx'] + delta['tx']
        }
        
        self.traffic_history.append(traffic_record)
        return traffic_record
    
    def get_24h_traffic(self):
        """获取过去24小时的总流量"""
        cutoff_time = datetime.now() - timedelta(hours=24)
        
        total_rx = 0
        total_tx = 0
        
        for record in self.traffic_history:
            if record['timestamp'] >= cutoff_time:
                total_rx += record['rx_bytes']
                total_tx += record['tx_bytes']
        
        return {
            'rx_bytes': total_rx,
            'tx_bytes': total_tx,
            'total_bytes': total_rx + total_tx,
            'rx_tb': total_rx / (1024**4),
            'tx_tb': total_tx / (1024**4),
            'total_tb': (total_rx + total_tx) / (1024**4)
        }
    
    def qb_login(self):
        """登录qBittorrent Web UI"""
        try:
            url = f"{self.config['qbittorrent']['host']}:{self.config['qbittorrent']['port']}/api/v2/auth/login"
            data = {
                'username': self.config['qbittorrent']['username'],
                'password': self.config['qbittorrent']['password']
            }
            
            response = requests.post(url, data=data, timeout=10)
            
            if response.status_code == 200 and response.text == 'Ok.':
                self.qb_cookie = response.cookies
                return True
            else:
                print(f"qBittorrent登录失败: {response.text}")
                return False
        except Exception as e:
            print(f"连接qBittorrent失败: {e}")
            return False
    
    def qb_set_speed_limit(self, download_limit, upload_limit):
        """设置qBittorrent速度限制（单位: KB/s, 0表示无限制）"""
        if not self.qb_cookie:
            if not self.qb_login():
                return False
        
        try:
            base_url = f"{self.config['qbittorrent']['host']}:{self.config['qbittorrent']['port']}/api/v2"
            
            # 设置下载速度限制
            dl_url = f"{base_url}/transfer/setDownloadLimit"
            requests.post(dl_url, data={'limit': download_limit * 1024}, cookies=self.qb_cookie, timeout=10)
            
            # 设置上传速度限制
            ul_url = f"{base_url}/transfer/setUploadLimit"
            requests.post(ul_url, data={'limit': upload_limit * 1024}, cookies=self.qb_cookie, timeout=10)
            
            return True
        except Exception as e:
            print(f"设置qBittorrent速度限制失败: {e}")
            self.qb_cookie = None
            return False
    
    def calculate_optimal_speed(self, usage_percent):
        """根据流量使用率计算最优速度限制（KB/s）"""
        warning_threshold = self.config['traffic']['warning_threshold']
        max_bandwidth = self.config['bandwidth']['max_bandwidth_mbps']
        throttled_bandwidth = self.config['bandwidth']['throttled_bandwidth_mbps']
        min_bandwidth = self.config['bandwidth']['min_bandwidth_mbps']
        
        if usage_percent >= 1.0:
            # 已达到或超过限制，使用最小带宽
            speed_limit = min_bandwidth * 125  # Mbps to KB/s
        elif usage_percent >= warning_threshold:
            # 在警告阈值和限制之间，渐进式降低速度
            # 从max_bandwidth线性降低到min_bandwidth
            ratio = (1.0 - usage_percent) / (1.0 - warning_threshold)
            speed_mbps = min_bandwidth + (max_bandwidth - min_bandwidth) * ratio
            speed_limit = speed_mbps * 125  # Mbps to KB/s
        else:
            # 低于警告阈值，使用最大带宽
            speed_limit = max_bandwidth * 125  # Mbps to KB/s
        
        return int(speed_limit)
    
    def adjust_qbittorrent_speed(self, traffic_24h):
        """根据24小时流量调整qBittorrent速度"""
        limit_tb = self.config['traffic']['limit_24h_tb']
        usage_percent = traffic_24h['total_tb'] / limit_tb
        
        # 计算最优速度（KB/s）
        optimal_speed = self.calculate_optimal_speed(usage_percent)
        
        # 设置速度限制
        success = self.qb_set_speed_limit(optimal_speed, optimal_speed)
        
        if success:
            # 检查是否需要切换限速状态
            warning_threshold = self.config['traffic']['warning_threshold']
            
            if usage_percent >= warning_threshold and not self.is_throttled:
                self.is_throttled = True
                print(f"⚠️ 流量使用率达到 {usage_percent*100:.1f}%，开始限速")
            elif usage_percent < warning_threshold and self.is_throttled:
                self.is_throttled = False
                print(f"✅ 流量使用率降至 {usage_percent*100:.1f}%，解除限速")
        
        return optimal_speed
    
    def send_telegram_message(self, text):
        """发送新的Telegram消息"""
        try:
            url = f"https://api.telegram.org/bot{self.config['telegram']['bot_token']}/sendMessage"
            data = {
                'chat_id': self.config['telegram']['channel_id'],
                'text': text,
                'parse_mode': 'HTML'
            }
            
            response = requests.post(url, data=data, timeout=10)
            result = response.json()
            
            if result.get('ok'):
                self.telegram_message_id = result['result']['message_id']
                return True
            else:
                print(f"发送Telegram消息失败: {result}")
                return False
        except Exception as e:
            print(f"发送Telegram消息异常: {e}")
            return False
    
    def update_telegram_message(self, text):
        """更新现有的Telegram消息"""
        if not self.telegram_message_id:
            return self.send_telegram_message(text)
        
        try:
            url = f"https://api.telegram.org/bot{self.config['telegram']['bot_token']}/editMessageText"
            data = {
                'chat_id': self.config['telegram']['channel_id'],
                'message_id': self.telegram_message_id,
                'text': text,
                'parse_mode': 'HTML'
            }
            
            response = requests.post(url, data=data, timeout=10)
            result = response.json()
            
            if not result.get('ok'):
                # 如果消息内容相同，Telegram会返回错误，这是正常的
                if 'message is not modified' not in str(result):
                    print(f"更新Telegram消息失败: {result}")
                    # 如果更新失败，尝试发送新消息
                    return self.send_telegram_message(text)
            
            return True
        except Exception as e:
            print(f"更新Telegram消息异常: {e}")
            return False
    
    def format_telegram_message(self, traffic_24h, current_speed_limit):
        """格式化Telegram消息"""
        limit_tb = self.config['traffic']['limit_24h_tb']
        usage_percent = traffic_24h['total_tb'] / limit_tb * 100
        
        # 状态图标
        if usage_percent >= 100:
            status_icon = "🔴"
            status_text = "已达限制"
        elif usage_percent >= self.config['traffic']['warning_threshold'] * 100:
            status_icon = "🟡"
            status_text = "接近限制"
        else:
            status_icon = "🟢"
            status_text = "正常"
        
        # 格式化消息
        message = f"""<b>🌐 服务器流量监控</b>

{status_icon} <b>状态:</b> {status_text}

<b>📊 过去24小时流量统计</b>
📥 下载: {traffic_24h['rx_tb']:.3f} TB ({traffic_24h['rx_bytes']/1024**3:.2f} GB)
📤 上传: {traffic_24h['tx_tb']:.3f} TB ({traffic_24h['tx_bytes']/1024**3:.2f} GB)
📦 总计: {traffic_24h['total_tb']:.3f} TB / {limit_tb:.1f} TB

<b>📈 使用率:</b> {usage_percent:.2f}%
<b>⚡ 当前限速:</b> {current_speed_limit/125:.0f} Mbps ({current_speed_limit:.0f} KB/s)

<b>🕐 更新时间:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""
        
        return message
    
    def run(self):
        """主运行循环"""
        print("流量监控服务启动...")
        print(f"配置: 24小时流量限制 {self.config['traffic']['limit_24h_tb']} TB")
        print(f"警告阈值: {self.config['traffic']['warning_threshold']*100}%")
        print(f"检查间隔: {self.config['traffic']['check_interval_seconds']} 秒")
        
        # 初始化：先获取一次网络状态作为基准
        self.get_network_stats()
        
        while True:
            try:
                # 记录当前流量
                current_record = self.record_traffic()
                
                # 计算过去24小时总流量
                traffic_24h = self.get_24h_traffic()
                
                # 调整qBittorrent速度
                current_speed_limit = self.adjust_qbittorrent_speed(traffic_24h)
                
                # 更新Telegram消息
                message = self.format_telegram_message(traffic_24h, current_speed_limit)
                self.update_telegram_message(message)
                
                # 控制台输出
                print(f"\n[{datetime.now().strftime('%H:%M:%S')}] "
                      f"24h流量: {traffic_24h['total_tb']:.3f} TB "
                      f"({traffic_24h['total_tb']/self.config['traffic']['limit_24h_tb']*100:.1f}%) "
                      f"限速: {current_speed_limit/125:.0f} Mbps")
                
                # 等待下一次检查
                time.sleep(self.config['traffic']['check_interval_seconds'])
                
            except KeyboardInterrupt:
                print("\n\n收到停止信号，正在退出...")
                break
            except Exception as e:
                print(f"\n错误: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(60)  # 出错后等待1分钟再继续


def main():
    """主函数"""
    # 检查配置文件
    config_path = 'config.json'
    if not os.path.exists(config_path):
        print(f"错误: 配置文件 {config_path} 不存在")
        print("请先创建配置文件并填入正确的配置信息")
        sys.exit(1)
    
    # 创建监控实例并运行
    monitor = NetworkTrafficMonitor(config_path)
    monitor.run()


if __name__ == '__main__':
    main()