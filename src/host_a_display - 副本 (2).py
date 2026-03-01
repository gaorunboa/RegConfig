# host_a_display.py (优化版 - 减少日志输出)
import tkinter as tk
from PIL import Image, ImageTk
import cv2
import numpy as np
import redis
import time
from config_manager import ConfigManager

def main():
    # 初始化配置管理器 - 使用正确的密码
    cm = ConfigManager(
        redis_host='localhost',      # 主机A本地Redis
        redis_password='Am147258369', # Redis密码
        pg_host='localhost',          # PostgreSQL也在本地
        pg_db='configdb',
        pg_user='postgres',
        pg_password='Am147258369'     # PostgreSQL密码
    )

    # 检查数据库连接
    if not cm.redis or not cm.pg_conn:
        print("❌ 数据库连接失败，程序退出")
        return

    # 临时禁用Redis日志（可选，如果要完全禁用ConfigManager的日志，需要修改config_manager.py）
    # 但这里我们通过减少get调用来避免日志

    # 一次性读取所有配置（避免循环中重复读取）
    try:
        # 基础显示配置
        display_x = int(cm.get('display_x', 100))
        display_y = int(cm.get('display_y', 100))
        display_width = int(cm.get('display_width', 800))
        display_height = int(cm.get('display_height', 200))
        
        # Redis连接参数
        redis_host = cm.get('redis_host', 'localhost')
        redis_port = int(cm.get('redis_port', 6379))
        redis_password = cm.get('redis_password', 'Am147258369')
        
        # 其他显示设置
        bg_opacity = float(cm.get('background_opacity', 0.7))
        debug_mode = cm.get('debug_mode', False)
        
        # 更新间隔（毫秒）- 一次性读取，后面不再改变
        update_interval = int(float(cm.get('image_update_interval', 0.1)) * 1000)
        
        print(f"📋 显示配置加载成功:")
        print(f"  位置: ({display_x}, {display_y})")
        print(f"  大小: {display_width}x{display_height}")
        print(f"  Redis: {redis_host}:{redis_port}")
        print(f"  更新间隔: {update_interval}ms")
        print(f"  调试模式: {debug_mode}")
        
    except Exception as e:
        print(f"❌ 读取配置失败: {e}")
        return

    # 连接Redis（用于读取图片）
    try:
        r = redis.Redis(
            host=redis_host, 
            port=redis_port, 
            password=redis_password,
            decode_responses=False,
            socket_connect_timeout=5,
            socket_keepalive=True  # 保持连接
        )
        # 测试连接
        r.ping()
        print("✅ Redis图片读取连接成功")
    except Exception as e:
        print(f"❌ Redis图片读取连接失败: {e}")
        return

    # 创建窗口
    root = tk.Tk()
    root.overrideredirect(True)
    root.geometry(f"{display_width}x{display_height}+{display_x}+{display_y}")
    root.attributes('-topmost', True)
    root.attributes('-alpha', bg_opacity)
    root.configure(bg='black')

    # 创建显示标签
    label = tk.Label(root, bg='black')
    label.pack(fill=tk.BOTH, expand=True)

    # 状态显示（仅在调试模式下）
    status_label = None
    if debug_mode:
        status_label = tk.Label(root, text="初始化...", fg='white', bg='black', font=('Arial', 10))
        status_label.pack(side=tk.BOTTOM)

    # 性能统计
    frame_count = 0
    last_log_time = time.time()
    last_image_time = 0

    # 图片更新函数
    def update_image():
        nonlocal frame_count, last_log_time, last_image_time
        
        try:
            # 从Redis获取图片
            jpeg_data = r.get('subtitle_image')
            
            current_time = time.time()
            
            if jpeg_data:
                # 解码JPEG数据
                arr = np.frombuffer(jpeg_data, np.uint8)
                img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                
                if img is not None and img.size > 0:
                    # 转换为RGB
                    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                    
                    # 获取图片原始尺寸
                    h, w = img.shape[:2]
                    
                    # 计算缩放比例，保持宽高比
                    scale = min(display_width / w, display_height / h)
                    new_w = int(w * scale)
                    new_h = int(h * scale)
                    
                    if new_w > 0 and new_h > 0:
                        # 缩放图片
                        img = cv2.resize(img, (new_w, new_h))
                        
                        # 创建黑色背景图
                        background = np.zeros((display_height, display_width, 3), dtype=np.uint8)
                        
                        # 计算居中位置
                        x_offset = (display_width - new_w) // 2
                        y_offset = (display_height - new_h) // 2
                        
                        # 将图片放在黑色背景中央
                        background[y_offset:y_offset+new_h, x_offset:x_offset+new_w] = img
                        
                        # 转换为PhotoImage
                        im = Image.fromarray(background)
                        imgtk = ImageTk.PhotoImage(image=im)
                        
                        # 更新显示
                        label.imgtk = imgtk
                        label.config(image=imgtk)
                        
                        last_image_time = current_time
                        frame_count += 1
                        
                        # 每5秒打印一次统计信息（仅在调试模式）
                        if debug_mode and current_time - last_log_time >= 5:
                            fps = frame_count / (current_time - last_log_time)
                            status_label.config(text=f"✓ FPS: {fps:.1f} | 图片: {w}x{h}")
                            frame_count = 0
                            last_log_time = current_time
                    elif debug_mode:
                        status_label.config(text="⚠ 图片尺寸无效")
                elif debug_mode:
                    status_label.config(text="⚠ 无效图片数据")
            else:
                # 没有新图片时显示提示（仅在调试模式，且每5秒更新一次）
                if debug_mode and current_time - last_log_time >= 5:
                    time_since_last = current_time - last_image_time if last_image_time > 0 else 0
                    status_label.config(text=f"⏳ 等待图片... {time_since_last:.1f}s")
                    last_log_time = current_time
                    
        except redis.exceptions.ConnectionError:
            if debug_mode and time.time() - last_log_time >= 5:
                status_label.config(text="❌ Redis连接断开")
                last_log_time = time.time()
            # 尝试重新连接
            try:
                r.ping()
            except:
                pass
                
        except Exception as e:
            if debug_mode and time.time() - last_log_time >= 5:
                status_label.config(text=f"❌ 错误: {str(e)[:20]}")
                last_log_time = time.time()
        
        # 使用固定的更新间隔（不再读取配置）
        root.after(update_interval, update_image)

    # 添加键盘退出功能
    def on_key_press(event):
        if event.keysym == 'Escape':
            print("\n👋 ESC按下，退出程序")
            root.quit()

    root.bind('<KeyPress>', on_key_press)
    root.focus_set()

    # 启动更新循环
    update_image()
    
    print("🚀 显示程序启动，按ESC退出")
    root.mainloop()
    
    # 清理资源
    cm.close()
    r.close()
    print("👋 程序已退出")

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 用户中断，程序退出")
    except Exception as e:
        print(f"❌ 程序异常: {e}")
        import traceback
        traceback.print_exc()