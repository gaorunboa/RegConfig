REM # 连接Redis
redis-cli -h 192.168.10.61 -a Am147258369

REM # 查看所有配置
HGETALL config:all

REM # 输出示例：
1) "default:default:redis_host"
2) "192.168.10.61"
3) "prod:app1:redis_host"
4) "192.168.1.100"
5) "dev:app2:redis_port"
6) "6380"

REM # 查询特定命名空间的配置
HSCAN config:all 0 MATCH "prod:*"

REM # 删除特定缓存键
REM HDEL config:all "default:default:test.key"
timeout 30
