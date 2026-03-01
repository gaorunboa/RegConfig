-- 1. 创建 transaction_facts 表（记录配置变更事件）
CREATE TABLE transaction_facts (
    transaction_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    transaction_type VARCHAR(50) NOT NULL,        -- 例如 'CONFIG_CHANGE'
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    source VARCHAR(100),                           -- 操作人/系统
    data_id VARCHAR(100),                           -- 配置项标识，如 'host_record'
    group_name VARCHAR(100),                        -- 组名，如 'pg_hba'
    namespace VARCHAR(100),                         -- 命名空间，如 'postgresql'
    metadata JSONB                                   -- 变更细节，可包含 old_line, new_line, change_reason 等
);

-- 为查询性能创建复合索引（按配置项快速检索）
CREATE INDEX idx_transaction_facts_config ON transaction_facts (namespace, group_name, data_id);

-- 可选：为 occurred_at 创建索引，加速时间范围查询
CREATE INDEX idx_transaction_facts_occurred_at ON transaction_facts (occurred_at);

-- 2. 创建 expected_config 表（期望值配置表，可从Git解析）
CREATE TABLE expected_config (
    namespace VARCHAR(100),
    group_name VARCHAR(100),
    data_id VARCHAR(100),
    expected_value TEXT NOT NULL,                    -- 期望的配置内容
    updated_at TIMESTAMPTZ DEFAULT now(),            -- 期望值更新时间
    PRIMARY KEY (namespace, group_name, data_id)     -- 联合主键，确保每个配置项唯一
);

-- 3. 插入演示数据到 transaction_facts
-- 模拟一次 pg_hba.conf 的修改事件
INSERT INTO transaction_facts (
    transaction_type,
    source,
    namespace,
    group_name,
    data_id,
    metadata
) VALUES (
    'CONFIG_CHANGE',
    'admin',
    'postgresql',
    'pg_hba',
    'host_record',
    jsonb_build_object(
        'file', 'pg_hba.conf',
        'old_line', '#host    all             all             192.168.10.0/24         md5',
        'new_line', 'host    all             all             192.168.10.0/24         scram-sha-256',
        'change_reason', 'allow remote connection with stronger auth'
    )
);

-- 插入第二条记录，模拟另一次变更
INSERT INTO transaction_facts (
    transaction_type,
    source,
    namespace,
    group_name,
    data_id,
    metadata
) VALUES (
    'CONFIG_CHANGE',
    'automation',
    'postgresql',
    'pg_hba',
    'host_record',
    jsonb_build_object(
        'file', 'pg_hba.conf',
        'old_line', 'host    all             all             192.168.10.0/24         scram-sha-256',
        'new_line', 'host    all             all             192.168.10.61/32        scram-sha-256',
        'change_reason', 'restrict to specific IP'
    )
);

-- 4. 插入演示数据到 expected_config
-- 假设从Git仓库解析出的期望配置是只允许特定IP
INSERT INTO expected_config (namespace, group_name, data_id, expected_value) VALUES (
    'postgresql',
    'pg_hba',
    'host_record',
    'host    all             all             192.168.10.61/32        scram-sha-256'
);

-- 可能还有其他配置项的期望值，例如另一个 data_id
INSERT INTO expected_config (namespace, group_name, data_id, expected_value) VALUES (
    'postgresql',
    'postgresql.conf',
    'listen_addresses',
    'listen_addresses = ''*'''
);

-- 5. 查看 transaction_facts 表中的数据
SELECT 
    transaction_id,
    transaction_type,
    occurred_at,
    source,
    namespace,
    group_name,
    data_id,
    metadata
FROM transaction_facts;

-- 6. 查看 expected_config 表中的数据
SELECT 
    namespace,
    group_name,
    data_id,
    expected_value,
    updated_at
FROM expected_config;

-- 7. （可选）演示配置对比视图
CREATE OR REPLACE VIEW config_comparison AS
SELECT
    e.namespace,
    e.group_name,
    e.data_id,
    e.expected_value,
    a.actual_value,
    CASE WHEN e.expected_value = a.actual_value THEN '一致' ELSE '不一致' END AS status
FROM expected_config e
LEFT JOIN LATERAL (
    SELECT metadata->>'new_line' AS actual_value
    FROM transaction_facts f
    WHERE f.namespace = e.namespace
      AND f.group_name = e.group_name
      AND f.data_id = e.data_id
      AND f.transaction_type = 'CONFIG_CHANGE'
    ORDER BY f.occurred_at DESC
    LIMIT 1
) a ON true;

-- 查询对比视图
SELECT * FROM config_comparison;