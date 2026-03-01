# host_a_display.py (修改版)
import tkinter as tk
from PIL import Image, ImageTk
import cv2
import numpy as np
import redis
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

    # 从配置读取显示设置
    try:
        display_x = int(cm.get('display_x', 100))
        display_y = int(cm.get('display_y', 100))
        display_width = int(cm.get('display_width', 800))
        display_height = int(cm.get('display_height', 200))
        
        # Redis连接参数（用于读取图片）
        redis_host = cm.get('redis_host', 'localhost')
        redis_port = int(cm.get('redis_port', 6379))
        redis_password = cm.get('redis_password', 'Am147258369')  # 从配置读取密码
        
        # 其他显示设置
        bg_opacity = float(cm.get('background_opacity', 0.7))
        debug_mode = cm.get('debug_mode', False)
        
        print(f"📋 显示配置加载成功:")
        print(f"  位置: ({display_x}, {display_y})")
        print(f"  大小: {display_width}x{display_height}")
        print(f"  Redis: {redis_host}:{redis_port}")
        
    except Exception as e:
        print(f"❌ 读取配置失败: {e}")
        return

    # 连接Redis（用于读取图片）- 使用正确的密码
    try:
        r = redis.Redis(
            host=redis_host, 
            port=redis_port, 
            password=redis_password,  # 添加密码
            decode_responses=False,    # 二进制数据，不自动解码
            socket_connect_timeout=5
        )
        # 测试连接
        r.ping()
        print("✅ Redis图片读取连接成功")
    except Exception as e:
        print(f"❌ Redis图片读取连接失败: {e}")
        return

    # 创建窗口
    root = tk.Tk()
    root.overrideredirect(True)  # 无边框
    root.geometry(f"{display_width}x{display_height}+{display_x}+{display_y}")
    root.attributes('-topmost', True)  # 置顶
    root.attributes('-alpha', bg_opacity)  # 设置透明度
    root.configure(bg='black')  # 背景色

    # 创建显示标签
    label = tk.Label(root, bg='black')
    label.pack(fill=tk.BOTH, expand=True)

    # 状态显示（可选，调试用）
    if debug_mode:
        status_label = tk.Label(root, text="初始化...", fg='white', bg='black')
        status_label.pack(side=tk.BOTTOM)

    # 图片更新函数
    def update_image():
        try:
            # 从Redis获取图片
            jpeg_data = r.get('subtitle_image')
            
            if jpeg_data:
                # 解码JPEG数据
                arr = np.frombuffer(jpeg_data, np.uint8)
                img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                
                if img is not None and img.size > 0:
                    # 转换为RGB（Tkinter需要的格式）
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
                        
                        if debug_mode:
                            status_label.config(text=f"✓ 更新: {w}x{h} → {display_width}x{display_height}")
                    else:
                        if debug_mode:
                            status_label.config(text="⚠ 图片尺寸无效")
                else:
                    if debug_mode:
                        status_label.config(text="⚠ 无效图片数据")
            else:
                if debug_mode:
                    status_label.config(text="⏳ 等待图片...")
                    
        except redis.exceptions.ConnectionError:
            if debug_mode:
                status_label.config(text="❌ Redis连接断开")
            # 尝试重新连接
            try:
                r.ping()
            except:
                pass
                
        except Exception as e:
            if debug_mode:
                status_label.config(text=f"❌ 错误: {str(e)[:20]}")
        
        # 每100ms轮询（可根据配置调整）
        update_interval = int(cm.get('image_update_interval', 0.1) * 1000)
        root.after(update_interval, update_image)

    # 添加键盘退出功能（按ESC退出）
    def on_key_press(event):
        if event.keysym == 'Escape':
            print("👋 ESC按下，退出程序")
            root.quit()

    root.bind('<KeyPress>', on_key_press)
    root.focus_set()  # 确保窗口可以接收键盘事件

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