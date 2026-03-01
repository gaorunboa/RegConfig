-- 连接到 configdb 数据库
\c configdb;

-- 查看所有配置
SELECT * FROM config;

-- 查看特定前缀的配置
SELECT * FROM config WHERE key LIKE 'app:%';

-- 查看最近更新的配置
SELECT * FROM config ORDER BY updated_at DESC LIMIT 10;