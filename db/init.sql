-- 创建数据库（如果不存在）
-- CREATE DATABASE configdb;

-- 设置编码
ALTER DATABASE configdb SET client_encoding TO 'UTF8';
-- =====================================================
-- 删除旧对象（如果存在）
-- =====================================================
DROP VIEW IF EXISTS config_by_prefix CASCADE;
DROP TRIGGER IF EXISTS update_config_updated_at ON config CASCADE;
DROP FUNCTION IF EXISTS update_updated_at_column() CASCADE;
DROP TABLE IF EXISTS config_history CASCADE;
DROP TABLE IF EXISTS config CASCADE;
-- =====================================================
-- 创建新表（三列结构）
-- =====================================================
-- 创建配置表（三级结构 + 自增主键）
CREATE TABLE IF NOT EXISTS config (
    id          BIGSERIAL PRIMARY KEY,                     -- 自增主键
    data_id     VARCHAR(255) NOT NULL,                      -- 配置项ID（键名）
    group_name  VARCHAR(100) NOT NULL,                      -- 分组名（应用或模块）
    namespace   VARCHAR(100) NOT NULL,                      -- 命名空间（如 dev, prod）
    value       TEXT NOT NULL,                               -- 配置值
    description TEXT,                                        -- 说明
    updated_at  TIMESTAMP DEFAULT NOW(),                     -- 更新时间
    -- CONSTRAINT unique_config UNIQUE (namespace, group_name, data_id)  -- 业务唯一键
	CONSTRAINT unique_config UNIQUE (data_id, group_name, namespace)  -- 业务唯一键
);

  --PRIMARY KEY (`id`),
  --UNIQUE KEY `uk_configinfo_datagrouptenant` (`data_id`,`group_id`,`tenant_id`)

-- 插入默认配置（使用默认 namespace 和 group）
INSERT INTO config (namespace, group_name, data_id, value, description) VALUES
('default', 'default', 'redis_host', '192.168.10.61', 'Redis服务器IP地址'),
('default', 'default', 'redis_port', '6379', 'Redis服务端口号'),
('default', 'default', 'redis_db', '0', 'Redis数据库编号'),
('default', 'default', 'screenshot_region', '[0, 0, 1920, 1080]', '屏幕截图区域：起点坐标和宽高'),
('default', 'default', 'color_lower_hsv', '[0, 0, 200]', '字幕颜色下限 [H, S, V]'),
('default', 'default', 'color_upper_hsv', '[180, 50, 255]', '字幕颜色上限 [H, S, V]'),
('default', 'default', 'min_subtitle_width', '200', '字幕区域最小宽度'),
('default', 'default', 'max_subtitle_height', '100', '字幕区域最大高度'),
('default', 'default', 'process_interval', '0.5', '字幕捕获处理间隔（秒）'),
('default', 'default', 'display_x', '100', '显示窗口左上角X坐标'),
('default', 'default', 'display_y', '100', '显示窗口左上角Y坐标'),
('default', 'default', 'display_width', '800', '显示窗口宽度'),
('default', 'default', 'display_height', '200', '显示窗口高度'),
('default', 'default', 'jpeg_quality', '80', 'JPEG压缩质量'),
('default', 'default', 'image_update_interval', '0.1', '图片更新间隔（秒）'),
('default', 'default', 'debug_mode', 'False', '调试模式'),
('default', 'default', 'save_debug_images', 'False', '保存调试图片'),
('default', 'default', 'connection_timeout', '5', '连接超时时间（秒）'),
('default', 'default', 'language', 'zh-CN', '字幕语言'),
('default', 'default', 'subtitle_position', 'bottom', '字幕位置'),
('default', 'default', 'background_opacity', '0.7', '背景透明度')
ON CONFLICT ON CONSTRAINT unique_config DO NOTHING;  -- 使用唯一约束处理冲突

-- 创建索引
CREATE INDEX IF NOT EXISTS idx_config_updated_at ON config(updated_at);

-- 创建更新时间戳自动更新的函数
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- 创建触发器
CREATE TRIGGER update_config_updated_at
    BEFORE UPDATE ON config
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- 添加注释
COMMENT ON TABLE config IS '系统配置表，类似Nacos的三级结构，使用自增主键+唯一约束';
COMMENT ON COLUMN config.namespace IS '命名空间，用于环境隔离（如 dev, prod）';
COMMENT ON COLUMN config.group_name IS '分组名，通常代表应用或模块';
COMMENT ON COLUMN config.data_id IS '配置项ID，即具体的键名';
COMMENT ON COLUMN config.value IS '配置值，支持字符串、数字、列表等';
COMMENT ON COLUMN config.description IS '配置说明';
COMMENT ON COLUMN config.updated_at IS '最后更新时间';
