REM REM # 连接Redis
REM # 连接Redis
redis-cli -h 192.168.10.61 -a Am147258369

REM # 写入一些示例配置数据到 config:all 哈希表
HSET config:all "default:default:redis_host" "192.168.10.61"
HSET config:all "default:default:redis_port" "6379"
HSET config:all "default:default:redis_password" "Am147258369"
HSET config:all "prod:app1:redis_host" "192.168.1.100"
HSET config:all "prod:app1:redis_port" "6379"
HSET config:all "prod:app1:redis_password" "prod123"
HSET config:all "dev:app2:redis_host" "192.168.2.200"
HSET config:all "dev:app2:redis_port" "6380"
HSET config:all "dev:app2:redis_password" "dev123"
HSET config:all "test:app3:redis_host" "192.168.3.150"
HSET config:all "test:app3:redis_port" "6381"
HSET config:all "test:app3:redis_timeout" "30"

REM # 确认数据写入成功 - 查看所有配置
HGETALL config:all

REM # 查看指定字段的值
HGET config:all "prod:app1:redis_host"

REM # 按命名空间查询（生产环境配置）
HSCAN config:all 0 MATCH "prod:*"

REM # 按命名空间查询（开发环境配置）
HSCAN config:all 0 MATCH "dev:*"

REM # 查看哈希表长度
HLEN config:all

REM # 获取所有字段名
HKEYS config:all

REM # 获取所有字段值
HVALS config:all

REM # 检查特定字段是否存在
HEXISTS config:all "prod:app1:redis_port"

REM # 删除测试数据（如果需要）
REM # HDEL config:all "test:app3:redis_timeout"
timeout 30


