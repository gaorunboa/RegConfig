#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
配置发布工具 - 唯一有权写入配置的程序
同时写入PostgreSQL和Redis Stream
"""

import redis
import time
import json
import ast
import psycopg2
from psycopg2.extras import RealDictCursor

# Redis服务器信息
REDIS_HOST = '192.168.10.61'
REDIS_PORT = 6379
REDIS_PASSWORD = 'Am147258369'
STREAM_KEY = 'config:stream'

# PostgreSQL服务器信息
PG_HOST = '192.168.10.61'
PG_PORT = 5432
PG_DB = 'configdb'
PG_USER = 'postgres'
PG_PASSWORD = 'Am147258369'

# 配置默认值
DEFAULT_CONFIG = {
    'screenshot_region': [0, 0, 1600, 900],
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

def print_header():
    """打印标题"""
    print("\n" + "=" * 60)
    print("配置发布工具 (同时写入PostgreSQL和Redis)")
    print("=" * 60)
    print(f"PostgreSQL: {PG_HOST}:{PG_PORT}/{PG_DB}")
    print(f"Redis: {REDIS_HOST}:{REDIS_PORT}")
    print("=" * 60)

def connect_postgresql():
    """连接PostgreSQL"""
    try:
        conn = psycopg2.connect(
            host=PG_HOST,
            port=PG_PORT,
            dbname=PG_DB,
            user=PG_USER,
            password=PG_PASSWORD,
            connect_timeout=5
        )
        # 设置客户端编码
        cur = conn.cursor()
        cur.execute("SET client_encoding TO 'UTF8'")
        cur.close()
        print("✅ PostgreSQL连接成功")
        return conn
    except Exception as e:
        print(f"❌ PostgreSQL连接失败: {e}")
        return None

def connect_redis():
    """连接Redis"""
    try:
        r = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            decode_responses=True,
            socket_connect_timeout=5
        )
        r.ping()
        print("✅ Redis连接成功")
        return r
    except Exception as e:
        print(f"❌ Redis连接失败: {e}")
        return None

def get_current_config_from_postgresql(conn):
    """从PostgreSQL获取当前配置"""
    config = DEFAULT_CONFIG.copy()
    
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT data_id, value FROM config 
            WHERE namespace = 'default' AND group_name = 'default'
        """)
        rows = cur.fetchall()
        cur.close()
        
        for row in rows:
            key = row['data_id']
            value_str = row['value']
            if key in config:
                try:
                    config[key] = ast.literal_eval(value_str)
                except:
                    config[key] = value_str
                    
    except Exception as e:
        print(f"⚠️ 从PostgreSQL读取配置失败: {e}")
    
    return config

def save_to_postgresql(conn, key, value, description=''):
    """保存配置到PostgreSQL"""
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO config (namespace, group_name, data_id, value, description, updated_at)
            VALUES (%s, %s, %s, %s, %s, NOW())
            ON CONFLICT ON CONSTRAINT unique_config DO UPDATE
            SET value = EXCLUDED.value, description = EXCLUDED.description, updated_at = NOW()
        """, ('default', 'default', key, str(value), description))
        conn.commit()
        cur.close()
        print(f"  ✅ 已写入PostgreSQL: {key} = {value}")
        return True
    except Exception as e:
        print(f"  ❌ 写入PostgreSQL失败: {e}")
        conn.rollback()
        return False

def publish_to_redis_stream(r, key, value):
    """发布配置到Redis Stream"""
    event_data = {
        'type': 'config.update',
        'namespace': 'default',
        'group': 'default',
        'key': key,
        'value': str(value),
        'updated_at': str(time.time())
    }
    
    try:
        msg_id = r.xadd(STREAM_KEY, event_data, maxlen=1000)
        print(f"  ✅ 已发布到Redis Stream: {key} = {value}")
        print(f"     消息ID: {msg_id}")
        return True
    except Exception as e:
        print(f"  ❌ 发布到Redis Stream失败: {e}")
        return False

def print_current_config(config):
    """打印当前配置"""
    print("\n" + "=" * 60)
    print("📋 当前配置值 (从PostgreSQL读取)")
    print("=" * 60)
    
    # 截图区域
    region = config['screenshot_region']
    print(f" 1. screenshot_region  : {region}")
    print(f"    └─ X={region[0]}, Y={region[1]}, 宽度={region[2]}, 高度={region[3]}")
    
    # 保存间隔
    print(f" 2. save_interval      : {config['save_interval']} 秒")
    print(f" 3. file_save_interval : {config['file_save_interval']} 秒")
    
    # JPEG质量
    print(f" 4. jpeg_quality       : {config['jpeg_quality']}")
    
    # 布尔值
    print(f" 5. debug_mode         : {config['debug_mode']}")
    print(f" 6. auto_crop          : {config['auto_crop']}")
    print(f" 7. crop_threshold     : {config['crop_threshold']}")
    print(f" 8. save_to_redis_enabled: {config['save_to_redis_enabled']}")
    print(f" 9. save_to_file_enabled : {config['save_to_file_enabled']}")
    print(f"10. save_dir           : {config['save_dir']}")
    
    print("=" * 60)

def print_menu():
    """打印菜单"""
    print("\n可修改的配置参数:")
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
    print("-" * 40)

def main():
    """主函数"""
    print_header()
    
    # 连接PostgreSQL
    pg_conn = connect_postgresql()
    if not pg_conn:
        input("\n按回车键退出...")
        return
    
    # 连接Redis
    r = connect_redis()
    if not r:
        pg_conn.close()
        input("\n按回车键退出...")
        return
    
    # 获取并显示当前配置
    current_config = get_current_config_from_postgresql(pg_conn)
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
                print("示例: [0,0,1600,900] 或 [100,100,800,600]")
                print("注意: 不要超出实际屏幕大小 (1600x900)")
                value_str = input("请输入新的截图区域: ").strip()
                
                try:
                    value = ast.literal_eval(value_str)
                    if isinstance(value, list) and len(value) == 4:
                        print(f"\n📝 正在保存配置...")
                        # 先保存到PostgreSQL
                        pg_success = save_to_postgresql(pg_conn, 'screenshot_region', value)
                        # 再发布到Redis Stream
                        redis_success = publish_to_redis_stream(r, 'screenshot_region', value)
                        
                        if pg_success and redis_success:
                            current_config['screenshot_region'] = value
                            print(f"\n✅ 配置已成功更新: {value}")
                        else:
                            print(f"\n⚠️ 配置更新部分成功")
                    else:
                        print("❌ 请输入有效的列表，例如: [0,0,1600,900]")
                except Exception as e:
                    print(f"❌ 格式错误: {e}")
            
            elif choice == '2':
                print(f"\n当前值: {current_config['save_interval']} 秒")
                value_str = input("请输入新的Redis保存间隔(秒): ").strip()
                try:
                    value = float(value_str)
                    if value > 0:
                        print(f"\n📝 正在保存配置...")
                        pg_success = save_to_postgresql(pg_conn, 'save_interval', value)
                        redis_success = publish_to_redis_stream(r, 'save_interval', value)
                        if pg_success and redis_success:
                            current_config['save_interval'] = value
                    else:
                        print("❌ 间隔必须大于0")
                except:
                    print("❌ 请输入有效的数字")
            
            elif choice == '3':
                print(f"\n当前值: {current_config['file_save_interval']} 秒")
                value_str = input("请输入新的文件保存间隔(秒): ").strip()
                try:
                    value = float(value_str)
                    if value > 0:
                        print(f"\n📝 正在保存配置...")
                        pg_success = save_to_postgresql(pg_conn, 'file_save_interval', value)
                        redis_success = publish_to_redis_stream(r, 'file_save_interval', value)
                        if pg_success and redis_success:
                            current_config['file_save_interval'] = value
                    else:
                        print("❌ 间隔必须大于0")
                except:
                    print("❌ 请输入有效的数字")
            
            elif choice == '4':
                print(f"\n当前值: {current_config['jpeg_quality']}")
                value_str = input("请输入新的JPEG质量(0-100): ").strip()
                try:
                    value = int(value_str)
                    if 0 <= value <= 100:
                        print(f"\n📝 正在保存配置...")
                        pg_success = save_to_postgresql(pg_conn, 'jpeg_quality', value)
                        redis_success = publish_to_redis_stream(r, 'jpeg_quality', value)
                        if pg_success and redis_success:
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
                    print(f"\n📝 正在保存配置...")
                    pg_success = save_to_postgresql(pg_conn, 'debug_mode', value)
                    redis_success = publish_to_redis_stream(r, 'debug_mode', value)
                    if pg_success and redis_success:
                        current_config['debug_mode'] = value
                else:
                    print("❌ 请输入 true 或 false")
            
            elif choice == '6':
                print(f"\n当前值: {current_config['auto_crop']}")
                value_str = input("请输入新的自动裁剪(true/false): ").strip().lower()
                if value_str in ['true', 'false']:
                    value = (value_str == 'true')
                    print(f"\n📝 正在保存配置...")
                    pg_success = save_to_postgresql(pg_conn, 'auto_crop', value)
                    redis_success = publish_to_redis_stream(r, 'auto_crop', value)
                    if pg_success and redis_success:
                        current_config['auto_crop'] = value
                else:
                    print("❌ 请输入 true 或 false")
            
            elif choice == '7':
                print(f"\n当前值: {current_config['crop_threshold']}")
                value_str = input("请输入新的裁剪阈值(0-255): ").strip()
                try:
                    value = int(value_str)
                    if 0 <= value <= 255:
                        print(f"\n📝 正在保存配置...")
                        pg_success = save_to_postgresql(pg_conn, 'crop_threshold', value)
                        redis_success = publish_to_redis_stream(r, 'crop_threshold', value)
                        if pg_success and redis_success:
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
                    print(f"\n📝 正在保存配置...")
                    pg_success = save_to_postgresql(pg_conn, 'save_to_redis_enabled', value)
                    redis_success = publish_to_redis_stream(r, 'save_to_redis_enabled', value)
                    if pg_success and redis_success:
                        current_config['save_to_redis_enabled'] = value
                else:
                    print("❌ 请输入 true 或 false")
            
            elif choice == '9':
                print(f"\n当前值: {current_config['save_to_file_enabled']}")
                value_str = input("请输入新的文件保存开关(true/false): ").strip().lower()
                if value_str in ['true', 'false']:
                    value = (value_str == 'true')
                    print(f"\n📝 正在保存配置...")
                    pg_success = save_to_postgresql(pg_conn, 'save_to_file_enabled', value)
                    redis_success = publish_to_redis_stream(r, 'save_to_file_enabled', value)
                    if pg_success and redis_success:
                        current_config['save_to_file_enabled'] = value
                else:
                    print("❌ 请输入 true 或 false")
            
            elif choice == '10':
                print(f"\n当前值: {current_config['save_dir']}")
                value = input("请输入新的保存目录名: ").strip()
                if value:
                    print(f"\n📝 正在保存配置...")
                    pg_success = save_to_postgresql(pg_conn, 'save_dir', value)
                    redis_success = publish_to_redis_stream(r, 'save_dir', value)
                    if pg_success and redis_success:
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
        if choice != '0' and choice.isdigit() and 1 <= int(choice) <= 10:
            print_current_config(current_config)
            input("\n按回车键继续...")
    
    # 关闭连接
    pg_conn.close()
    r.close()

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f"程序出错: {e}")
        input("按回车键退出...")