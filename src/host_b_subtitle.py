# host_b_subtitle.py
import cv2
import numpy as np
import mss
import time
import redis
import json
import threading
import os
from config_manager import ConfigManager

# 全局配置缓存
config_cache = {}
# 添加全局变量定义
screenshot_region = None
save_interval = None
jpeg_quality = None
debug_mode = None
file_save_interval = None
auto_crop = None
crop_threshold = None
save_to_redis_enabled = None
save_to_file_enabled = None
monitor = None
monitor_info = None
last_redis_save_time = 0
last_file_save_time = 0

# Redis服务器地址
REDIS_HOST = '192.168.10.61'
REDIS_PORT = 6379
REDIS_PASSWORD = 'Am147258369'

# 配置服务器地址
CONFIG_SERVER = '192.168.10.61'
CONFIG_REDIS_PASSWORD = 'Am147258369'
CONFIG_POSTGRES_PASSWORD = 'Am147258369'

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

def on_config_change(namespace, group, key, value, event_type):
    """配置变更回调函数 - 只读模式，只更新缓存"""
    global config_cache
    
    if event_type == 'update':
        # 转换值为Python对象
        if isinstance(value, str):
            try:
                # 尝试解析为Python对象
                value = eval(value)
                print(f"  解析后的值: {value}")
            except:
                # 如果解析失败，保持原样
                pass
        
        # 直接更新缓存
        old_value = config_cache.get(key)
        print(f"\n🔄 收到配置更新: {key}")
        print(f"  旧值: {old_value}")
        print(f"  新值: {value}")
        
        config_cache[key] = value
        
        # 立即更新本地变量
        update_config_from_cache()
        
        # 打印当前配置
        print_current_config()
        
        # 检查配置是否合适并给出建议
        check_config_suitability()
        
    elif event_type == 'delete':
        if key in config_cache:
            old_value = config_cache[key]
            del config_cache[key]
            print(f"🗑️ 配置删除: {key} (旧值: {old_value})")

def check_config_suitability():
    """检查配置是否合适，给出建议（但不修改）"""
    global monitor_info, screenshot_region
    
    if not monitor_info:
        return
    
    left, top, width, height = screenshot_region
    screen_width = monitor_info['width']
    screen_height = monitor_info['height']
    
    suggestions = []
    
    # 检查是否超出屏幕
    if left + width > screen_width:
        suggestions.append(f"   ⚠️ 建议: 区域宽度 {width} 超出屏幕，最大可用宽度为 {screen_width - left}")
    if top + height > screen_height:
        suggestions.append(f"   ⚠️ 建议: 区域高度 {height} 超出屏幕，最大可用高度为 {screen_height - top}")
    
    # 检查区域大小
    if width < 100:
        suggestions.append(f"   ⚠️ 建议: 区域宽度 {width} 可能太小，建议至少100像素")
    if height < 100:
        suggestions.append(f"   ⚠️ 建议: 区域高度 {height} 可能太小，建议至少100像素")
    
    # 检查保存间隔
    if save_interval < 0.1:
        suggestions.append(f"   ⚠️ 建议: Redis保存间隔 {save_interval}s 太短，可能影响性能")
    if file_save_interval < 1.0:
        suggestions.append(f"   ⚠️ 建议: 文件保存间隔 {file_save_interval}s 太短，建议至少1秒")
    
    if suggestions:
        print("\n📋 配置建议（仅显示，不自动修改）:")
        for suggestion in suggestions:
            print(suggestion)
        print()

def validate_screenshot_region(region):
    """验证截图区域是否有效 - 只检查不修改"""
    global monitor_info
    
    if not monitor_info:
        return region
    
    left, top, width, height = region
    screen_width = monitor_info['width']
    screen_height = monitor_info['height']
    
    # 只检查并给出警告，不自动修改
    issues = []
    if left < 0:
        issues.append("X坐标不能为负数")
    if top < 0:
        issues.append("Y坐标不能为负数")
    if left + width > screen_width:
        issues.append(f"区域超出屏幕右边界 (最大宽度 {screen_width})")
    if top + height > screen_height:
        issues.append(f"区域超出屏幕下边界 (最大高度 {screen_height})")
    if width <= 0:
        issues.append("宽度必须大于0")
    if height <= 0:
        issues.append("高度必须大于0")
    
    if issues:
        print("\n⚠️ 配置问题（请使用配置发布工具修改）:")
        for issue in issues:
            print(f"   {issue}")
        print()
    
    return region  # 返回原值，不自动修改

def update_config_from_cache():
    """从缓存更新本地变量 - 只读取不写入"""
    global screenshot_region, save_interval, jpeg_quality, debug_mode, monitor
    global file_save_interval, auto_crop, crop_threshold
    global save_to_redis_enabled, save_to_file_enabled
    
    print("\n--- 更新本地变量 ---")
    print("当前缓存内容:")
    for key in ['screenshot_region', 'save_interval', 'file_save_interval', 'jpeg_quality', 
                'debug_mode', 'auto_crop', 'crop_threshold', 'save_to_redis_enabled', 
                'save_to_file_enabled', 'save_dir']:
        if key in config_cache:
            print(f"  {key}: {config_cache[key]}")
    
    # 从缓存获取配置，如果为None则使用默认值
    screenshot_region = config_cache.get('screenshot_region')
    if screenshot_region is None:
        screenshot_region = DEFAULT_CONFIG['screenshot_region']
        print(f"使用默认截图区域: {screenshot_region}")
    else:
        print(f"使用缓存截图区域: {screenshot_region}")
    
    # 验证但不修改
    validate_screenshot_region(screenshot_region)
    
    save_interval = config_cache.get('save_interval')
    if save_interval is None:
        save_interval = DEFAULT_CONFIG['save_interval']
    else:
        save_interval = float(save_interval)
    
    file_save_interval = config_cache.get('file_save_interval')
    if file_save_interval is None:
        file_save_interval = DEFAULT_CONFIG['file_save_interval']
    else:
        file_save_interval = float(file_save_interval)
    
    jpeg_quality = config_cache.get('jpeg_quality')
    if jpeg_quality is None:
        jpeg_quality = DEFAULT_CONFIG['jpeg_quality']
    else:
        jpeg_quality = int(jpeg_quality)
    
    debug_mode = config_cache.get('debug_mode')
    if debug_mode is None:
        debug_mode = DEFAULT_CONFIG['debug_mode']
    else:
        if isinstance(debug_mode, str):
            debug_mode = debug_mode.lower() == 'true'
    
    auto_crop = config_cache.get('auto_crop')
    if auto_crop is None:
        auto_crop = DEFAULT_CONFIG['auto_crop']
    else:
        if isinstance(auto_crop, str):
            auto_crop = auto_crop.lower() == 'true'
    
    crop_threshold = config_cache.get('crop_threshold')
    if crop_threshold is None:
        crop_threshold = DEFAULT_CONFIG['crop_threshold']
    else:
        crop_threshold = int(crop_threshold)
    
    save_to_redis_enabled = config_cache.get('save_to_redis_enabled')
    if save_to_redis_enabled is None:
        save_to_redis_enabled = DEFAULT_CONFIG['save_to_redis_enabled']
    else:
        if isinstance(save_to_redis_enabled, str):
            save_to_redis_enabled = save_to_redis_enabled.lower() == 'true'
    
    save_to_file_enabled = config_cache.get('save_to_file_enabled')
    if save_to_file_enabled is None:
        save_to_file_enabled = DEFAULT_CONFIG['save_to_file_enabled']
    else:
        if isinstance(save_to_file_enabled, str):
            save_to_file_enabled = save_to_file_enabled.lower() == 'true'
    
    # 更新监控区域
    monitor = {
        'left': screenshot_region[0],
        'top': screenshot_region[1],
        'width': screenshot_region[2],
        'height': screenshot_region[3]
    }
    
    print(f"更新后的截图区域: {screenshot_region}")
    print(f"更新后的monitor: {monitor}")

def print_current_config():
    """打印当前所有配置参数"""
    global monitor_info
    
    print("\n" + "=" * 50)
    print("🔧 当前运行配置")
    print("=" * 50)
    
    # 解析截图区域
    left, top, width, height = screenshot_region
    
    print(f"   截图区域: X={left}, Y={top} | 宽度={width}, 高度={height}")
    if monitor_info:
        print(f"   实际屏幕: {monitor_info['width']}x{monitor_info['height']}")
        # 如果区域超出屏幕，显示警告
        if left + width > monitor_info['width'] or top + height > monitor_info['height']:
            print(f"   ⚠️ 警告: 截图区域超出屏幕范围，请使用配置发布工具调整")
    
    print(f"   保存间隔: Redis={save_interval}s | 文件={file_save_interval}s")
    print(f"   自动裁剪: {'开启' if auto_crop else '关闭'} (阈值:{crop_threshold})")
    print(f"   JPEG质量: {jpeg_quality} | 调试模式:{debug_mode}")
    print("=" * 50)

def print_save_info(save_type, count, img_shape, save_path=None):
    """统一的保存信息打印函数"""
    timestamp = time.strftime('%H:%M:%S')
    h, w = img_shape[:2] if len(img_shape) == 3 else img_shape
    left, top, width, height = screenshot_region
    
    if save_type == 'redis':
        print(f"\n📤 [{timestamp}] Redis #{count}")
        print(f"   区域: X={left},Y={top} | {width}x{height}")
        print(f"   尺寸: {w}x{h} | 间隔:{save_interval}s")
    
    elif save_type == 'file':
        filename = os.path.basename(save_path) if save_path else f"subtitle_{time.strftime('%Y%m%d_%H%M%S')}.jpg"
        print(f"\n💾 [{timestamp}] 文件 #{count}")
        print(f"   文件: {filename}")
        print(f"   区域: X={left},Y={top} | {width}x{height}")
        print(f"   尺寸: {w}x{h} | 间隔:{file_save_interval}s")

def print_status_summary(redis_count, file_count, frame_count):
    """打印状态摘要"""
    global last_redis_save_time, last_file_save_time, current_time, screenshot_region
    
    print("\n" + "=" * 50)
    print("📊 状态摘要")
    print("=" * 50)
    
    # 显示当前截图区域
    left, top, width, height = screenshot_region
    print(f"   当前截图区域: X={left}, Y={top} | {width}x{height}")
    
    # 显示保存统计
    print(f"   保存统计: Redis={redis_count}次 | 文件={file_count}次 | 总帧数={frame_count}")
    
    # 显示下一次保存时间
    next_redis = last_redis_save_time + save_interval - current_time
    next_file = last_file_save_time + file_save_interval - current_time
    if next_redis < 0:
        next_redis = 0
    if next_file < 0:
        next_file = 0
    print(f"   下次保存: Redis={next_redis:.1f}s后 | 文件={next_file:.1f}s后")
    print("=" * 50)

def init_config_with_fallback():
    """初始化配置，带降级方案 - 只读模式"""
    global config_cache, monitor_info
    
    print("=" * 50)
    print("主机B字幕捕获程序启动...")
    print("=" * 50)
    print(f"本机地址: {REDIS_HOST}")
    print("=" * 50)
    
    # 先获取实际屏幕尺寸
    try:
        sct = mss.mss()
        monitor_info = sct.monitors[1]  # 主显示器
        actual_width = monitor_info['width']
        actual_height = monitor_info['height']
        print(f"📺 检测到实际屏幕: {actual_width}x{actual_height}")
        # 更新默认配置为实际屏幕大小
        DEFAULT_CONFIG['screenshot_region'] = [0, 0, actual_width, actual_height]
    except:
        print("⚠️ 无法检测屏幕尺寸，使用默认配置")
    
    # 先使用默认值初始化缓存
    for key, value in DEFAULT_CONFIG.items():
        config_cache[key] = value
    
    # 尝试连接配置管理器
    try:
        print(f"\n尝试连接配置服务器 {CONFIG_SERVER}...")
        cm = ConfigManager(
            redis_host=CONFIG_SERVER,
            redis_password=CONFIG_REDIS_PASSWORD,
            pg_host=CONFIG_SERVER,
            pg_db='configdb',
            pg_user='postgres',
            pg_password=CONFIG_POSTGRES_PASSWORD
        )
        
        print("✅ 配置管理器初始化成功")
        
        # 读取所有需要的配置
        config_keys = list(DEFAULT_CONFIG.keys())
        
        for key in config_keys:
            try:
                value = cm.get(key)
                if value is not None:
                    config_cache[key] = value
                    print(f"✅ 加载配置: {key} = {value}")
                else:
                    print(f"⚠️ 使用默认配置: {key} = {DEFAULT_CONFIG[key]}")
            except Exception as e:
                print(f"⚠️ 加载配置 {key} 失败: {e}")
        
        # 订阅配置变更
        try:
            cm.subscribe(on_config_change, keys=config_keys)
            print("✅ 配置变更订阅成功")
        except Exception as e:
            print(f"⚠️ 配置订阅失败: {e}")
        
        return cm
        
    except Exception as e:
        print(f"❌ 连接配置服务器失败: {e}")
        print("使用默认配置继续运行...")
        return None

def connect_redis():
    """连接Redis服务器（只用于读取和发送图片）"""
    try:
        print(f"\n尝试连接Redis服务器 {REDIS_HOST}:{REDIS_PORT} ...")
        r = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            decode_responses=False,
            socket_connect_timeout=5,
            socket_timeout=5,
            socket_keepalive=True
        )
        # 测试连接
        r.ping()
        print("✅ Redis服务器连接成功")
        
        # 清空旧数据
        try:
            r.delete('subtitle_image')
            r.delete('subtitle_timestamp')
            print("🧹 已清空旧数据")
        except:
            pass
        
        return r
    except Exception as e:
        print(f"❌ Redis服务器连接失败: {e}")
        return None

def ensure_save_dir():
    """确保保存目录存在"""
    save_dir = config_cache.get('save_dir', 'subtitle_images')
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
        print(f"📁 创建保存目录: {save_dir}")
    return save_dir

def crop_black_borders(img, threshold=10):
    """
    自动裁剪图像的黑边
    threshold: 像素值小于此值视为黑色
    """
    if img is None:
        return img
    
    h, w = img.shape[:2]
    
    # 转换为灰度图
    if len(img.shape) == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img
    
    # 找出不是黑色的行和列
    row_means = np.mean(gray, axis=1)
    col_means = np.mean(gray, axis=0)
    
    # 找到非黑色的行范围
    non_black_rows = np.where(row_means > threshold)[0]
    non_black_cols = np.where(col_means > threshold)[0]
    
    if len(non_black_rows) == 0 or len(non_black_cols) == 0:
        if debug_mode:
            print("⚠️ 图像全黑，不进行裁剪")
        return img
    
    # 获取裁剪边界
    top = non_black_rows[0]
    bottom = non_black_rows[-1] + 1
    left = non_black_cols[0]
    right = non_black_cols[-1] + 1
    
    # 添加一点边距
    margin = 2
    top = max(0, top - margin)
    bottom = min(h, bottom + margin)
    left = max(0, left - margin)
    right = min(w, right + margin)
    
    # 裁剪图像
    cropped = img[top:bottom, left:right]
    
    if debug_mode:
        print(f"  裁剪: {w}x{h} -> {right-left}x{bottom-top}")
    
    return cropped

def add_test_overlay(img, redis_count, file_count):
    """添加测试信息到图像上"""
    if not debug_mode:
        return img
    
    h, w = img.shape[:2]
    img_copy = img.copy()
    
    # 添加时间戳
    current_time_str = time.strftime("%Y-%m-%d %H:%M:%S")
    cv2.putText(img_copy, f"Host B - {current_time_str}", (10, 30), 
               cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
    
    # 添加保存计数
    y_pos = 70
    if save_to_redis_enabled:
        cv2.putText(img_copy, f"Redis保存: {redis_count}", (10, y_pos),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2)
        y_pos += 40
    
    if save_to_file_enabled:
        cv2.putText(img_copy, f"文件保存: {file_count}", (10, y_pos),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        y_pos += 40
    
    # 添加截图区域信息
    left, top, width, height = screenshot_region
    region_text = f"截图区域: X={left},Y={top} 宽={width},高={height}"
    cv2.putText(img_copy, region_text, (10, y_pos),
               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
    y_pos += 30
    
    # 添加图像尺寸
    size_text = f"图像尺寸: 宽={w}px, 高={h}px"
    cv2.putText(img_copy, size_text, (10, y_pos),
               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
    y_pos += 30
    
    # 添加保存间隔信息
    interval_text = f"保存间隔: Redis={save_interval}s, 文件={file_save_interval}s"
    cv2.putText(img_copy, interval_text, (10, y_pos),
               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
    
    return img_copy

def main():
    global config_cache, monitor, debug_mode, save_interval
    global jpeg_quality, screenshot_region, file_save_interval
    global auto_crop, crop_threshold
    global save_to_redis_enabled, save_to_file_enabled
    global monitor_info, last_redis_save_time, last_file_save_time, current_time
    
    # 初始化配置
    cm = init_config_with_fallback()
    
    # 更新本地变量
    update_config_from_cache()
    
    # 确保保存目录存在
    save_dir = ensure_save_dir()
    
    # 连接Redis服务器（只用于发送图片）
    r = connect_redis()
    
    if not r:
        print("⚠️ 无法连接Redis服务器，程序将继续运行但无法发送图片")

    # 初始化截图
    try:
        sct = mss.mss()
        print("✅ 屏幕捕获初始化成功")
        
        # 获取实际屏幕信息
        monitor_info = sct.monitors[1]  # 主显示器
        print(f"📺 实际屏幕尺寸: 宽度={monitor_info['width']}, 高度={monitor_info['height']}")
        
    except Exception as e:
        print(f"❌ 屏幕捕获初始化失败: {e}")
        return
    
    # 打印当前配置
    print_current_config()
    
    last_config_check = time.time()
    config_check_interval = 1
    last_redis_save_time = 0
    last_file_save_time = 0
    last_status_print = 0
    status_interval = 30  # 每30秒打印一次状态摘要
    redis_save_count = 0
    file_save_count = 0
    frame_count = 0
    error_count = 0

    print("\n🚀 开始主循环 (按 Ctrl+C 停止)")
    left, top, width, height = screenshot_region
    print(f"   截图区域: X={left}, Y={top} | {width}x{height}")
    print(f"   Redis保存: {'启用' if save_to_redis_enabled else '禁用'} ({save_interval}秒)")
    print(f"   文件保存: {'启用' if save_to_file_enabled else '禁用'} ({file_save_interval}秒)")
    print(f"   自动裁剪黑边: {auto_crop}")
    print(f"   保存目录: {save_dir}")
    
    while True:
        try:
            current_time = time.time()
            frame_count += 1
            
            # 定期打印状态摘要（每30秒）
            if current_time - last_status_print >= status_interval:
                print_status_summary(redis_save_count, file_save_count, frame_count)
                last_status_print = current_time
            
            # 定期从缓存更新本地变量
            if current_time - last_config_check >= config_check_interval:
                update_config_from_cache()
                last_config_check = current_time
            
            # 确保monitor已定义
            if monitor is None:
                time.sleep(0.1)
                continue
            
            # 截图
            img = np.array(sct.grab(monitor))
            
            # 自动裁剪黑边（如果开启）
            if auto_crop:
                img = crop_black_borders(img, crop_threshold)
            
            # 标记是否需要保存
            save_to_redis = False
            save_to_file = False
            
            # 检查Redis保存间隔
            if save_to_redis_enabled and (current_time - last_redis_save_time >= save_interval):
                save_to_redis = True
                last_redis_save_time = current_time
            
            # 检查文件保存间隔
            if save_to_file_enabled and (current_time - last_file_save_time >= file_save_interval):
                save_to_file = True
                last_file_save_time = current_time
            
            # 如果至少需要保存一种，则处理图片
            if save_to_redis or save_to_file:
                # 添加测试信息（如果调试模式开启）
                save_img = add_test_overlay(img, redis_save_count, file_save_count) if debug_mode else img
                
                # 编码为JPEG
                _, jpeg_data = cv2.imencode('.jpg', save_img, 
                                           [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality])
                
                # 保存到Redis
                if save_to_redis and r is not None:
                    try:
                        r.set('subtitle_image', jpeg_data.tobytes())
                        r.set('subtitle_timestamp', str(current_time))
                        
                        redis_save_count += 1
                        error_count = 0
                        
                        print_save_info('redis', redis_save_count, save_img.shape)
                        
                    except Exception as e:
                        error_count += 1
                        if error_count <= 3:
                            print(f"❌ Redis写入失败: {e}")
                        elif error_count == 4:
                            print("⚠️ Redis写入错误过多，停止打印错误信息")
                
                # 保存到文件
                if save_to_file:
                    try:
                        file_time = time.strftime('%Y%m%d_%H%M%S')
                        filename = f"subtitle_{file_time}.jpg"
                        filepath = os.path.join(save_dir, filename)
                        
                        cv2.imwrite(filepath, save_img)
                        file_save_count += 1
                        
                        print_save_info('file', file_save_count, save_img.shape, filepath)
                        
                    except Exception as e:
                        print(f"❌ 文件保存失败: {e}")
            
            # 显示进度点
            if frame_count % 10 == 0:
                print(".", end="", flush=True)
            
            time.sleep(0.01)
            
        except KeyboardInterrupt:
            print("\n\n👋 接收到退出信号")
            break
        except Exception as e:
            print(f"\n❌ 主循环错误: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(1)

    # 清理
    cv2.destroyAllWindows()
    print(f"\n📊 统计:")
    print(f"   - 总帧数: {frame_count}")
    print(f"   - Redis保存: {redis_save_count} 张")
    print(f"   - 文件保存: {file_save_count} 张")
    print(f"   - 保存目录: {save_dir}")
    print("主机B程序退出")

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n主机B程序退出")
    except Exception as e:
        print(f"程序异常退出: {e}")
        import traceback
        traceback.print_exc()