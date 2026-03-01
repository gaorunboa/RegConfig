# host_a_display.py
import cv2
import numpy as np
import redis
import time
from config_manager import ConfigManager

# 全局配置缓存
config_cache = {}

def on_config_change(namespace, group, key, value, event_type):
    """配置变更回调函数"""
    global config_cache
    
    if event_type == 'update':
        config_cache[key] = value
        print(f"🔄 配置更新: {key} = {value}")
    elif event_type == 'delete':
        if key in config_cache:
            del config_cache[key]
            print(f"🗑️ 配置删除: {key}")

def update_config_from_cache():
    """从缓存更新本地变量"""
    global redis_host, redis_port, redis_password
    global window_name, display_width, display_height
    global bg_color, text_color
    
    redis_host = config_cache.get('redis_host', '192.168.10.61')
    redis_port = int(config_cache.get('redis_port', 6379))
    redis_password = config_cache.get('redis_password', 'Am147258369')
    window_name = config_cache.get('window_name', 'Subtitle Display')
    # 只读取初始配置，不强制设置窗口大小
    display_width = int(config_cache.get('display_width', 1280))
    display_height = int(config_cache.get('display_height', 720))
    bg_color = config_cache.get('bg_color', [0, 0, 0])
    text_color = config_cache.get('text_color', [255, 255, 255])

def main():
    global config_cache
    
    print("=" * 50)
    print("主机A字幕显示程序启动...")
    print("=" * 50)
    print("✨ 窗口大小可以自由调整，不会被自动恢复")
    print("📏 直接用鼠标拖动窗口边缘即可调整大小")
    print("⌨️  按 'q' 键退出程序")
    print("=" * 50)
    
    # 初始化配置管理器
    try:
        cm = ConfigManager(
            redis_host='192.168.10.61',
            redis_password='Am147258369',
            pg_host='192.168.10.61',
            pg_db='configdb',
            pg_user='postgres',
            pg_password='Am147258369'
        )
        print("✅ 配置管理器初始化成功")
    except Exception as e:
        print(f"❌ 配置管理器初始化失败: {e}")
        print("使用默认配置继续运行...")
        cm = None

    # 配置键列表
    config_keys = [
        'redis_host', 'redis_port', 'redis_password',
        'window_name', 'display_width', 'display_height',
        'bg_color', 'text_color'
    ]
    
    # 默认配置
    default_config = {
        'redis_host': '192.168.10.61',
        'redis_port': 6379,
        'redis_password': 'Am147258369',
        'window_name': 'Subtitle Display',
        'display_width': 1280,
        'display_height': 720,
        'bg_color': [0, 0, 0],
        'text_color': [255, 255, 255]
    }
    
    # 加载配置
    for key in config_keys:
        try:
            if cm:
                value = cm.get(key)
                if value is not None:
                    config_cache[key] = value
                    print(f"✅ 加载配置: {key} = {value}")
                else:
                    config_cache[key] = default_config[key]
                    print(f"⚠️ 使用默认配置: {key} = {default_config[key]}")
            else:
                config_cache[key] = default_config[key]
                print(f"⚠️ 使用默认配置: {key} = {default_config[key]}")
        except Exception as e:
            config_cache[key] = default_config[key]
            print(f"⚠️ 加载配置 {key} 失败，使用默认值: {default_config[key]}")
    
    # 更新本地变量
    update_config_from_cache()
    
    # 订阅配置变更
    if cm:
        try:
            cm.subscribe(on_config_change, keys=config_keys)
            print("✅ 配置变更订阅成功")
        except Exception as e:
            print(f"⚠️ 配置订阅失败: {e}")

    # 初始化Redis连接（用于接收图片）
    try:
        print(f"尝试连接Redis服务器 {redis_host}:{redis_port} ...")
        r = redis.Redis(
            host=redis_host, 
            port=redis_port, 
            password=redis_password,
            decode_responses=False,
            socket_keepalive=True,
            socket_connect_timeout=5,
            socket_timeout=5
        )
        # 测试连接
        r.ping()
        print("✅ Redis连接成功")
    except Exception as e:
        print(f"❌ Redis连接失败: {e}")
        return

    # 创建显示窗口 - 使用WINDOW_NORMAL允许自由调整大小
    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    # 设置初始窗口大小
    cv2.resizeWindow(window_name, display_width, display_height)
    print(f"✅ 显示窗口创建成功: {window_name}")
    print(f"📐 初始窗口大小: {display_width}x{display_height}")
    print("👉 您现在可以用鼠标自由调整窗口大小了！")
    
    # 移除自动调整窗口大小的定时器
    # 只保留其他配置的更新检查
    last_config_check = time.time()
    config_check_interval = 30  # 增加到30秒才检查一次其他配置
    frame_count = 0
    error_count = 0
    no_data_count = 0
    
    # 记录当前窗口大小
    current_width = display_width
    current_height = display_height

    print("开始主循环...")
    print("提示: 按 'q' 键退出程序")
    
    while True:
        try:
            current_time = time.time()
            
            # 定期更新非窗口大小的配置（延长检查间隔）
            if current_time - last_config_check >= config_check_interval:
                update_config_from_cache()
                # 注意：这里不再自动调整窗口大小
                last_config_check = current_time
            
            # 获取当前窗口大小（用于调整图像显示）
            try:
                rect = cv2.getWindowImageRect(window_name)
                if rect and rect[2] > 0 and rect[3] > 0:
                    current_width, current_height = rect[2], rect[3]
            except:
                # 如果获取失败，使用之前的值
                pass
            
            # 从Redis获取图片
            try:
                image_data = r.get('subtitle_image')
                
                if image_data:
                    # 将字节数据解码为图像
                    nparr = np.frombuffer(image_data, np.uint8)
                    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    
                    if img is not None:
                        # 调整图像大小以适应当前窗口大小
                        if img.shape[1] != current_width or img.shape[0] != current_height:
                            img = cv2.resize(img, (current_width, current_height))
                        
                        # 显示图像
                        cv2.imshow(window_name, img)
                        frame_count += 1
                        no_data_count = 0
                        
                        if frame_count % 100 == 0:
                            print(f"✅ 已显示 {frame_count} 帧字幕图片")
                    else:
                        # 图像解码失败，显示提示信息
                        no_data_count += 1
                        show_no_data_window(window_name, current_width, current_height, 
                                          "Failed to decode image", no_data_count)
                else:
                    # 没有数据，显示等待提示
                    no_data_count += 1
                    show_no_data_window(window_name, current_width, current_height, 
                                      "Waiting for subtitle data...", no_data_count)
                    
            except Exception as e:
                error_count += 1
                if error_count <= 5:
                    print(f"❌ Redis读取失败: {e}")
                show_no_data_window(window_name, current_width, current_height, 
                                  f"Error: {str(e)[:30]}", error_count)
            
            # 检查按键
            key = cv2.waitKey(30) & 0xFF
            if key == ord('q'):
                print("👋 用户请求退出")
                break
            
        except KeyboardInterrupt:
            print("\n👋 接收到退出信号")
            break
        except Exception as e:
            print(f"❌ 主循环错误: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(1)

    # 清理
    cv2.destroyAllWindows()
    print("程序退出")

def show_no_data_window(window_name, width, height, message, count):
    """显示无数据时的提示窗口"""
    # 创建黑色背景
    img = np.zeros((height, width, 3), dtype=np.uint8)
    
    # 添加提示文字
    font = cv2.FONT_HERSHEY_SIMPLEX
    text_size = cv2.getTextSize(message, font, 1, 2)[0]
    text_x = (width - text_size[0]) // 2
    text_y = height // 2
    
    cv2.putText(img, message, (text_x, text_y), font, 1, (255, 255, 255), 2)
    
    # 添加计数信息
    count_message = f"Count: {count}"
    cv2.putText(img, count_message, (10, 30), font, 0.6, (100, 100, 100), 1)
    
    # 添加时间信息
    time_message = time.strftime("%Y-%m-%d %H:%M:%S")
    cv2.putText(img, time_message, (10, height - 20), font, 0.5, (100, 100, 100), 1)
    
    cv2.imshow(window_name, img)

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n主机A程序退出")
    except Exception as e:
        print(f"程序异常退出: {e}")
        import traceback
        traceback.print_exc()