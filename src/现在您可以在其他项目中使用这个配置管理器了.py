from config_manager import ConfigManager

# 创建配置管理器实例
cm = ConfigManager()

# 存储不同类型的配置
cm.set("app:name", "My Application", "应用名称")
cm.set("app:version", "1.0.0", "版本号")
cm.set("app:debug", True, "调试模式")
cm.set("app:ports", [8000, 8001, 8002], "服务端口列表")
cm.set("app:config", {"theme": "dark", "language": "zh-CN"}, "应用配置")

# 读取配置
app_name = cm.get("app:name")
debug_mode = cm.get("app:debug")
ports = cm.get("app:ports")
print(f"应用名称: {app_name}")
print(f"调试模式: {debug_mode}")
print(f"端口列表: {ports}")

# 批量设置
batch_config = {
    "database:host": "192.168.10.61",
    "database:port": 5432,
    "database:name": "mydb",
    "database:user": "app_user"
}
cm.set_many(batch_config, "数据库配置")

# 获取所有数据库相关配置
db_configs = cm.get_all_with_prefix("database:")
print("数据库配置:", db_configs)

# 删除配置
cm.delete("test:connection")

# 关闭连接
cm.close()