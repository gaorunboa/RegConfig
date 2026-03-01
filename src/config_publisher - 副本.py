#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
配置发布工具 - 用于通过Redis发布新的配置参数
修复命令格式问题
"""

import redis
import subprocess
import time
import json

# Redis服务器信息
REDIS_HOST = '192.168.10.61'
REDIS_PORT = 6379
REDIS_PASSWORD = 'Am147258369'
STREAM_KEY = 'config:stream'

# 配置默认值（与主程序保持一致）
DEFAULT_CONFIG = {
    'screenshot_region': [0, 0, 1920, 1080],
    'save_interval': 1.0,
    'file_save_interval': 30.0,
    'jpeg_quality': 85,
    'debug_mode': True,
    'auto_crop': True,
    'crop_threshold': 10,
    'save_to_redis_enabled': True,
    'save_to_file_enabled': True,
    'save_dir': 'subtitle_images'
}

def get_current_config():
    """从Redis获取当前配置（通过读取最近的配置变更）"""
    config = DEFAULT_CONFIG.copy()
    
    try:
        # 连接Redis
        r = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            decode_responses=True,
            socket_connect_timeout=3
        )
        
        # 读取最近的配置变更记录
        messages = r.xrevrange(STREAM_KEY, count=50)  # 读取最近50条
        
        # 按时间顺序处理消息，找出每个key的最新值
        for msg_id, msg_data in messages:
            if msg_data.get('type') == 'config.update':
                key = msg_data.get('key')
                value_str = msg_data.get('value')
                if key in config:
                    try:
                        # 尝试解析值
                        config[key] = eval(value_str)
                    except:
                        config[key] = value_str
        
        r.close()
    except Exception as e:
        print(f"⚠️ 读取当前配置失败: {e}")
        print("将显示默认配置")
    
    return config

def print_current_config(config):
    """打印当前配置"""
    print("\n" + "=" * 60)
    print("📋 当前配置值")
    print("=" * 60)
    
    # 截图区域
    region = config['screenshot_region']
    print(f" 1. screenshot_region  : {region}  (X={region[0]}, Y={region[1]}, 宽={region[2]}, 高={region[3]})")
    
    # 保存间隔
    print(f" 2. save_interval      : {config['save_interval']} 秒")
    print(f" 3. file_save_interval : {config['file_save_interval']} 秒")
    
    # JPEG质量
    print(f" 4. jpeg_quality       : {config['jpeg_quality']}")
    
    # 布尔值显示
    print(f" 5. debug_mode         : {config['debug_mode']}")
    print(f" 6. auto_crop          : {config['auto_crop']}")
    print(f" 7. crop_threshold     : {config['crop_threshold']}")
    print(f" 8. save_to_redis_enabled: {config['save_to_redis_enabled']}")
    print(f" 9. save_to_file_enabled : {config['save_to_file_enabled']}")
    print(f"10. save_dir           : {config['save_dir']}")
    
    print("=" * 60)

def print_menu():
    """打印菜单"""
    print("\n" + "=" * 50)
    print("配置发布工具 - 简易版")
    print("=" * 50)
    print("可修改的配置参数:")
    print(" 1. screenshot_region  - 截图区域 [x, y, width, height]")
    print(" 2. save_interval      - Redis保存间隔 (秒)")
    print(" 3. file_save_interval - 文件保存间隔 (秒)")
    print(" 4. jpeg_quality       - JPEG质量 (0-100)")
    print(" 5. debug_mode         - 调试模式 (true/false)")
    print(" 6. auto_crop          - 自动裁剪黑边 (true/false)")
    print(" 7. crop_threshold     - 裁剪阈值 (0-255)")
    print(" 8. save_to_redis_enabled - Redis保存开关 (true/false)")
    print(" 9. save_to_file_enabled  - 文件保存开关 (true/false)")
    print("10. save_dir           - 保存目录名")
    print(" 0. 退出")
    print("-" * 50)
    print("提示: 先查看当前配置，再选择要修改的项目")
    print("-" * 50)

def publish_config(key, value):
    """发布配置 - 使用Redis Python客户端直接发布"""
    try:
        # 连接Redis
        r = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            decode_responses=True,
            socket_connect_timeout=5
        )
        
        # 准备事件数据
        event_data = {
            'type': 'config.update',
            'namespace': 'default',
            'group': 'default',
            'key': key,
            'value': str(value),
            'updated_at': str(time.time())
        }
        
        # 发布到Redis Stream
        msg_id = r.xadd(STREAM_KEY, event_data, maxlen=1000)
        
        print(f"\n✅ 成功发布: {key} = {value}")
        print(f"   消息ID: {msg_id}")
        
        r.close()
        return True
        
    except Exception as e:
        print(f"\n❌ 发布失败: {e}")
        return False

def main():
    """主函数"""
    # 先测试redis连接
    print("测试Redis连接...")
    try:
        r = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            decode_responses=True,
            socket_connect_timeout=3
        )
        r.ping()
        print("✅ Redis连接成功")
        r.close()
    except Exception as e:
        print(f"❌ Redis连接失败: {e}")
        input("\n按回车键退出...")
        return
    
    # 获取并显示当前配置
    current_config = get_current_config()
    print_current_config(current_config)
    
    while True:
        print_menu()
        
        try:
            choice = input("请选择要修改的参数 (0-10): ").strip()
            
            if choice == '0':
                print("👋 再见！")
                break
            
            elif choice == '1':
                print(f"\n当前值: {current_config['screenshot_region']}")
                print("示例: [0,0,1920,1080] 或 [100,100,800,600]")
                value_str = input("请输入新的截图区域: ").strip()
                try:
                    # 尝试解析为列表
                    value = eval(value_str)
                    if publish_config('screenshot_region', value):
                        current_config['screenshot_region'] = value
                except:
                    print("❌ 格式错误，请使用正确的列表格式")
            
            elif choice == '2':
                print(f"\n当前值: {current_config['save_interval']} 秒")
                value_str = input("请输入新的Redis保存间隔(秒): ").strip()
                try:
                    value = float(value_str)
                    if publish_config('save_interval', value):
                        current_config['save_interval'] = value
                except:
                    print("❌ 请输入有效的数字")
            
            elif choice == '3':
                print(f"\n当前值: {current_config['file_save_interval']} 秒")
                value_str = input("请输入新的文件保存间隔(秒): ").strip()
                try:
                    value = float(value_str)
                    if publish_config('file_save_interval', value):
                        current_config['file_save_interval'] = value
                except:
                    print("❌ 请输入有效的数字")
            
            elif choice == '4':
                print(f"\n当前值: {current_config['jpeg_quality']}")
                value_str = input("请输入新的JPEG质量(0-100): ").strip()
                try:
                    value = int(value_str)
                    if 0 <= value <= 100:
                        if publish_config('jpeg_quality', value):
                            current_config['jpeg_quality'] = value
                    else:
                        print("❌ 请输入0-100之间的数字")
                except:
                    print("❌ 请输入有效的整数")
            
            elif choice == '5':
                print(f"\n当前值: {current_config['debug_mode']}")
                value_str = input("请输入新的调试模式(true/false): ").strip().lower()
                if value_str in ['true', 'false']:
                    value = (value_str == 'true')
                    if publish_config('debug_mode', value):
                        current_config['debug_mode'] = value
                else:
                    print("❌ 请输入 true 或 false")
            
            elif choice == '6':
                print(f"\n当前值: {current_config['auto_crop']}")
                value_str = input("请输入新的自动裁剪(true/false): ").strip().lower()
                if value_str in ['true', 'false']:
                    value = (value_str == 'true')
                    if publish_config('auto_crop', value):
                        current_config['auto_crop'] = value
                else:
                    print("❌ 请输入 true 或 false")
            
            elif choice == '7':
                print(f"\n当前值: {current_config['crop_threshold']}")
                value_str = input("请输入新的裁剪阈值(0-255): ").strip()
                try:
                    value = int(value_str)
                    if 0 <= value <= 255:
                        if publish_config('crop_threshold', value):
                            current_config['crop_threshold'] = value
                    else:
                        print("❌ 请输入0-255之间的数字")
                except:
                    print("❌ 请输入有效的整数")
            
            elif choice == '8':
                print(f"\n当前值: {current_config['save_to_redis_enabled']}")
                value_str = input("请输入新的Redis保存开关(true/false): ").strip().lower()
                if value_str in ['true', 'false']:
                    value = (value_str == 'true')
                    if publish_config('save_to_redis_enabled', value):
                        current_config['save_to_redis_enabled'] = value
                else:
                    print("❌ 请输入 true 或 false")
            
            elif choice == '9':
                print(f"\n当前值: {current_config['save_to_file_enabled']}")
                value_str = input("请输入新的文件保存开关(true/false): ").strip().lower()
                if value_str in ['true', 'false']:
                    value = (value_str == 'true')
                    if publish_config('save_to_file_enabled', value):
                        current_config['save_to_file_enabled'] = value
                else:
                    print("❌ 请输入 true 或 false")
            
            elif choice == '10':
                print(f"\n当前值: {current_config['save_dir']}")
                value = input("请输入新的保存目录名: ").strip()
                if value:
                    if publish_config('save_dir', value):
                        current_config['save_dir'] = value
                else:
                    print("❌ 目录名不能为空")
            
            else:
                print("❌ 无效选择，请输入0-10之间的数字")
                
        except KeyboardInterrupt:
            print("\n👋 再见！")
            break
        except Exception as e:
            print(f"❌ 错误: {e}")
        
        # 每次修改后显示更新后的配置
        if choice != '0':
            print("\n" + "=" * 40)
            print("📋 更新后的配置")
            print("=" * 40)
            for key, value in current_config.items():
                if key == 'screenshot_region':
                    print(f"   {key}: {value} (X={value[0]}, Y={value[1]}, 宽={value[2]}, 高={value[3]})")
                else:
                    print(f"   {key}: {value}")
            print("=" * 40)
            
            input("\n按回车键继续...")

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f"程序出错: {e}")
        input("按回车键退出...")