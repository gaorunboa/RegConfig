#!/usr/bin/env python
# -*- coding: utf-8 -*-

import os
import sys

# CRITICAL: Set environment variables BEFORE any other imports
os.environ['PGCLIENTENCODING'] = 'UTF8'
os.environ['LANG'] = 'en_US.UTF-8'
os.environ['LC_ALL'] = 'en_US.UTF-8'
os.environ['PYTHONIOENCODING'] = 'utf-8'

# Force Windows console to UTF-8
if sys.platform == 'win32':
    try:
        import subprocess
        subprocess.run('chcp 65001', shell=True, capture_output=True)
    except:
        pass

# Now import other modules
import redis
import psycopg2
import json
import threading
import time
from utils import str_to_python, python_to_str

class ConfigManager:
    """
    配置管理器，提供类似注册表的键值存储，支持多租户隔离。
    使用 Redis Streams 作为配置变更的事件总线。
    缓存键格式: {namespace}:{group}:{data_id}
    """
    def __init__(self, redis_host='192.168.10.61', redis_port=6379, redis_db=0, redis_password='Am147258369',
                 pg_host='192.168.10.61', pg_port=5432, pg_db='configdb',
                 pg_user='postgres', pg_password='Am147258369', 
                 stream_key='config:stream',          # Redis Stream 键名
                 consumer_group='config_group',        # 消费者组名
                 consumer_name=None,                    # 消费者名，不指定则自动生成
                 default_namespace='default', 
                 default_group='default'):
        
        self.stream_key = stream_key
        self.consumer_group = consumer_group
        self.consumer_name = consumer_name or f"consumer-{os.getpid()}"
        self.default_namespace = default_namespace
        self.default_group = default_group
        self._listener_thread = None
        self._running = False
        self._callbacks = []  # 存储回调函数
        
        # Redis connection
        try:
            self.redis = redis.Redis(
                host=redis_host, 
                port=redis_port, 
                db=redis_db,
                password=redis_password,
                decode_responses=True,   # 字符串解码
                socket_connect_timeout=5,
                charset='utf-8',
                errors='strict'
            )
            self.redis.ping()
            print("✅ Redis连接成功")
            
            # 创建消费者组（如果不存在）
            self._ensure_consumer_group()
            
        except Exception as e:
            print(f"❌ Redis连接失败: {e}")
            self.redis = None
        
        # PostgreSQL connection - with multiple fallback methods
        self.pg_conn = None
        connection_attempts = [
            # Method 1: With client_encoding parameter
            lambda: psycopg2.connect(
                host=pg_host, port=pg_port, dbname=pg_db,
                user=pg_user, password=pg_password,
                connect_timeout=5, client_encoding='UTF8'
            ),
            # Method 2: With connection string
            lambda: psycopg2.connect(
                f"host='{pg_host}' port='{pg_port}' dbname='{pg_db}' "
                f"user='{pg_user}' password='{pg_password}' "
                f"client_encoding='UTF8' connect_timeout=5"
            ),
            # Method 3: Without encoding (fallback)
            lambda: psycopg2.connect(
                host=pg_host, port=pg_port, dbname=pg_db,
                user=pg_user, password=pg_password,
                connect_timeout=5
            )
        ]
        
        for attempt, connect_func in enumerate(connection_attempts, 1):
            try:
                print(f"尝试连接PostgreSQL (方法 {attempt})...")
                self.pg_conn = connect_func()
                
                # Set client encoding explicitly after connection
                if self.pg_conn:
                    cur = self.pg_conn.cursor()
                    cur.execute("SET client_encoding TO 'UTF8';")
                    cur.execute("SHOW client_encoding")
                    encoding = cur.fetchone()
                    cur.close()
                    print(f"✅ PostgreSQL连接成功 (方法 {attempt}, 编码: {encoding[0]})")
                    break
                    
            except Exception as e:
                print(f"  方法 {attempt} 失败: {type(e).__name__}: {e}")
                if self.pg_conn:
                    try:
                        self.pg_conn.close()
                    except:
                        pass
                    self.pg_conn = None
                continue
        
        if not self.pg_conn:
            print("❌ 所有PostgreSQL连接方法均失败")

    def _ensure_consumer_group(self):
        """确保消费者组存在"""
        try:
            # 检查流是否存在
            if not self.redis.exists(self.stream_key):
                # 创建空流并添加一个虚拟消息来创建组
                self.redis.xadd(self.stream_key, {'init': '1'}, maxlen=1)
                self.redis.xtrim(self.stream_key, maxlen=0)  # 删除所有消息
                
            # 创建消费者组
            try:
                self.redis.xgroup_create(self.stream_key, self.consumer_group, id='0', mkstream=True)
                print(f"✅ 创建消费者组: {self.consumer_group}")
            except redis.exceptions.ResponseError as e:
                if 'BUSYGROUP' in str(e):
                    # 组已存在
                    pass
                else:
                    raise
        except Exception as e:
            print(f"⚠️ 消费者组初始化失败: {e}")

    def _make_cache_key(self, data_id, namespace=None, group=None):
        """
        构建Redis键: {namespace}:{group}:{data_id}
        """
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        return f"{ns}:{grp}:{data_id}"

    def _parse_cache_key(self, cache_key):
        """
        解析Redis键，返回 (namespace, group, data_id)
        格式: {namespace}:{group}:{data_id}
        """
        parts = cache_key.split(':', 2)
        if len(parts) == 3:
            return parts[0], parts[1], parts[2]
        return self.default_namespace, self.default_group, cache_key

    def get(self, key, default=None, namespace=None, group=None):
        """
        获取配置值，直接从PostgreSQL读取（保证数据一致性）
        """
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        
        if not self.pg_conn:
            print("⚠️ 数据库连接未初始化")
            return default

        # 从PostgreSQL获取
        try:
            cur = self.pg_conn.cursor()
            cur.execute("SELECT value FROM config WHERE namespace = %s AND group_name = %s AND data_id = %s",
                        (ns, grp, key))
            row = cur.fetchone()
            cur.close()
            if row:
                return str_to_python(row[0])
        except Exception as e:
            print(f"⚠️ PostgreSQL读取失败: {e}")

        return default

    def set(self, key, value, description='', namespace=None, group=None):
        """
        设置配置值，写入PostgreSQL后发布变更事件到Redis Stream
        """
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        str_value = python_to_str(value)
        
        # 写入PostgreSQL
        try:
            cur = self.pg_conn.cursor()
            cur.execute("""
                INSERT INTO config (namespace, group_name, data_id, value, description, updated_at)
                VALUES (%s, %s, %s, %s, %s, NOW())
                ON CONFLICT ON CONSTRAINT unique_config DO UPDATE
                SET value = EXCLUDED.value, description = EXCLUDED.description, updated_at = NOW()
                RETURNING updated_at
            """, (ns, grp, key, str_value, description))
            
            # 获取更新时间
            updated_at = cur.fetchone()[0]
            self.pg_conn.commit()
            cur.close()
            print(f"✅ 配置已写入PostgreSQL: {ns}/{grp}/{key} = {value}")
            
            # 发布变更事件到Redis Stream
            if self.redis:
                event_data = {
                    'type': 'config.update',
                    'namespace': ns,
                    'group': grp,
                    'key': key,
                    'value': str_value,
                    'description': description,
                    'updated_at': str(updated_at)
                }
                
                self.redis.xadd(
                    self.stream_key,
                    event_data,
                    maxlen=1000  # 保留最近1000条变更记录
                )
                print(f"✅ 配置变更事件已发布到Stream: {ns}/{grp}/{key}")
                
        except Exception as e:
            print(f"❌ PostgreSQL写入失败: {e}")
            self.pg_conn.rollback()
            return
            
    def set_many(self, mapping, description='', namespace=None, group=None):
        """
        批量设置配置。
        mapping: dict {key: value}
        所有项使用相同的 namespace/group 和 description。
        """
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        
        try:
            cur = self.pg_conn.cursor()
            
            for key, value in mapping.items():
                str_value = python_to_str(value)
                
                # PostgreSQL
                cur.execute("""
                    INSERT INTO config (namespace, group_name, data_id, value, description, updated_at)
                    VALUES (%s, %s, %s, %s, %s, NOW())
                    ON CONFLICT ON CONSTRAINT unique_config DO UPDATE
                    SET value = EXCLUDED.value, description = EXCLUDED.description, updated_at = NOW()
                """, (ns, grp, key, str_value, description))
                
            self.pg_conn.commit()
            cur.close()
            print(f"✅ 已批量写入PostgreSQL: {len(mapping)} 条配置 (namespace={ns}, group={grp})")
            
            # 批量发布变更事件（每个配置单独发布，便于消费者精确处理）
            if self.redis:
                for key, value in mapping.items():
                    str_value = python_to_str(value)
                    event_data = {
                        'type': 'config.update',
                        'namespace': ns,
                        'group': grp,
                        'key': key,
                        'value': str_value,
                        'description': description,
                        'updated_at': str(time.time())
                    }
                    
                    self.redis.xadd(
                        self.stream_key,
                        event_data,
                        maxlen=1000
                    )
                print(f"✅ 已发布 {len(mapping)} 条配置变更事件到Stream")
                
        except Exception as e:
            print(f"❌ PostgreSQL批量写入失败: {e}")
            self.pg_conn.rollback()
            return

    def delete(self, key, namespace=None, group=None):
        """删除配置项并发布删除事件"""
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        
        # 从PostgreSQL删除
        try:
            cur = self.pg_conn.cursor()
            cur.execute("DELETE FROM config WHERE namespace = %s AND group_name = %s AND data_id = %s",
                        (ns, grp, key))
            self.pg_conn.commit()
            cur.close()
            print(f"✅ 已从PostgreSQL删除: {ns}/{grp}/{key}")
            
            # 发布删除事件
            if self.redis:
                event_data = {
                    'type': 'config.delete',
                    'namespace': ns,
                    'group': grp,
                    'key': key,
                    'updated_at': str(time.time())
                }
                
                self.redis.xadd(
                    self.stream_key,
                    event_data,
                    maxlen=1000
                )
                print(f"✅ 配置删除事件已发布到Stream: {ns}/{grp}/{key}")
                
        except Exception as e:
            print(f"❌ PostgreSQL删除失败: {e}")
            self.pg_conn.rollback()

    def subscribe(self, callback, namespace=None, group=None, keys=None):
        """
        订阅配置变更
        callback: 回调函数，接收参数 (namespace, group, key, value, event_type)
        namespace: 如果指定，只监听特定命名空间
        group: 如果指定，只监听特定分组
        keys: 如果指定，只监听特定key列表
        """
        self._callbacks.append({
            'callback': callback,
            'namespace': namespace,
            'group': group,
            'keys': keys
        })
        
        # 如果还没有启动监听线程，启动它
        if not self._running:
            self._start_listener()

    def _start_listener(self):
        """启动流监听线程"""
        self._running = True
        self._listener_thread = threading.Thread(target=self._listen_stream, daemon=True)
        self._listener_thread.start()
        print(f"✅ 配置监听线程已启动，消费者: {self.consumer_name}")

    def _listen_stream(self):
        """监听Redis Stream"""
        last_id = '>'  # '>' 表示只接收未传递给其他消费者的消息
        
        while self._running:
            try:
                # 读取消息
                messages = self.redis.xreadgroup(
                    self.consumer_group,
                    self.consumer_name,
                    {self.stream_key: last_id},
                    count=10,
                    block=5000  # 阻塞5秒
                )
                
                if messages:
                    for stream, stream_messages in messages:
                        for msg_id, msg_data in stream_messages:
                            try:
                                # 处理消息
                                self._process_message(msg_data)
                                # 确认消息处理完成
                                self.redis.xack(self.stream_key, self.consumer_group, msg_id)
                            except Exception as e:
                                print(f"⚠️ 处理消息失败: {e}")
                                
            except Exception as e:
                print(f"⚠️ 监听流时出错: {e}")
                time.sleep(1)

    def _process_message(self, msg_data):
        """处理收到的消息"""
        event_type = msg_data.get('type')
        
        if event_type == 'config.update':
            ns = msg_data.get('namespace')
            grp = msg_data.get('group')
            key = msg_data.get('key')
            value = str_to_python(msg_data.get('value'))
            
            # 通知所有匹配的回调
            for cb_info in self._callbacks:
                # 检查命名空间过滤
                if cb_info['namespace'] and cb_info['namespace'] != ns:
                    continue
                # 检查分组过滤
                if cb_info['group'] and cb_info['group'] != grp:
                    continue
                # 检查key列表过滤
                if cb_info['keys'] and key not in cb_info['keys']:
                    continue
                    
                try:
                    cb_info['callback'](ns, grp, key, value, 'update')
                except Exception as e:
                    print(f"⚠️ 回调函数执行失败: {e}")
                    
        elif event_type == 'config.delete':
            ns = msg_data.get('namespace')
            grp = msg_data.get('group')
            key = msg_data.get('key')
            
            for cb_info in self._callbacks:
                if cb_info['namespace'] and cb_info['namespace'] != ns:
                    continue
                if cb_info['group'] and cb_info['group'] != grp:
                    continue
                if cb_info['keys'] and key not in cb_info['keys']:
                    continue
                    
                try:
                    cb_info['callback'](ns, grp, key, None, 'delete')
                except Exception as e:
                    print(f"⚠️ 回调函数执行失败: {e}")

    def get_all_with_prefix(self, prefix, namespace=None, group=None):
        """
        获取指定前缀的所有配置项，返回字典。
        直接从PostgreSQL查询（保证数据一致性）
        """
        if not self.pg_conn:
            print("⚠️ 数据库连接未初始化")
            return {}
            
        try:
            cur = self.pg_conn.cursor()
            
            # 构建查询条件
            query = "SELECT namespace, group_name, data_id, value FROM config WHERE data_id LIKE %s"
            params = [f"{prefix}%"]
            
            if namespace is not None:
                query += " AND namespace = %s"
                params.append(namespace)
            if group is not None:
                query += " AND group_name = %s"
                params.append(group)
                
            cur.execute(query, params)
            rows = cur.fetchall()
            cur.close()
            
            result = {}
            for ns, grp, data_id, value in rows:
                # 如果指定了namespace/group，只返回符合条件的
                if (namespace is None or ns == namespace) and (group is None or grp == group):
                    result[data_id] = str_to_python(value)
                    
            return result
            
        except Exception as e:
            print(f"⚠️ PostgreSQL读取失败: {e}")
            return {}

    def get_all_by_namespace(self, namespace):
        """获取指定命名空间下的所有配置"""
        return self.get_all_with_prefix('', namespace=namespace)

    def get_all_by_group(self, namespace, group):
        """获取指定命名空间和分组下的所有配置"""
        return self.get_all_with_prefix('', namespace=namespace, group=group)

    def get_history(self, key, namespace=None, group=None, limit=100):
        """
        获取配置的变更历史（从Stream中读取）
        """
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        cache_key = self._make_cache_key(key, ns, grp)
        
        try:
            # 从Stream读取历史消息
            messages = self.redis.xrevrange(self.stream_key, '+', '-', count=limit)
            history = []
            
            for msg_id, msg_data in messages:
                if (msg_data.get('type') in ['config.update', 'config.delete'] and
                    msg_data.get('namespace') == ns and
                    msg_data.get('group') == grp and
                    msg_data.get('key') == key):
                    history.append({
                        'id': msg_id,
                        'type': msg_data.get('type'),
                        'value': str_to_python(msg_data.get('value')) if 'value' in msg_data else None,
                        'description': msg_data.get('description', ''),
                        'timestamp': msg_data.get('updated_at')
                    })
                    
            return history
            
        except Exception as e:
            print(f"⚠️ 读取历史失败: {e}")
            return []

    def close(self):
        """关闭连接"""
        self._running = False
        if self._listener_thread and self._listener_thread.is_alive():
            self._listener_thread.join(timeout=2)
            
        if self.pg_conn:
            self.pg_conn.close()
            print("✅ PostgreSQL连接已关闭")
        if self.redis:
            self.redis.close()
            print("✅ Redis连接已关闭")


# =====================================================
# 测试代码
# =====================================================
if __name__ == "__main__":
    print("=" * 50)
    print("ConfigManager Redis Streams 测试")
    print("=" * 50)
    
    def on_config_change(namespace, group, key, value, event_type):
        """配置变更回调函数示例"""
        if event_type == 'update':
            print(f"🔄 配置更新: {namespace}/{group}/{key} = {value}")
        else:
            print(f"🗑️ 配置删除: {namespace}/{group}/{key}")
    
    cm = None
    try:
        # 1. 初始化
        print("\n📡 正在测试数据库连接...")
        cm = ConfigManager()
        
        if not cm.redis or not cm.pg_conn:
            print("\n❌ 数据库连接测试失败！")
            exit(1)
        
        print("\n✅ 所有数据库连接成功！")
        
        # 2. 订阅配置变更
        cm.subscribe(on_config_change)
        
        # 3. 测试设置配置
        print("\n" + "=" * 50)
        print("测试配置设置和事件发布")
        print("=" * 50)
        
        cm.set('test.key', 'Hello Streams!', '测试配置')
        cm.set('test.key2', [1, 2, 3], '列表测试')
        
        # 等待事件处理
        time.sleep(1)
        
        # 4. 测试批量设置
        print("\n" + "=" * 50)
        print("测试批量设置")
        print("=" * 50)
        
        cm.set_many({
            'batch.key1': 100,
            'batch.key2': {'a': 1, 'b': 2},
            'batch.key3': True
        }, '批量测试')
        
        time.sleep(1)
        
        # 5. 测试获取配置
        print("\n" + "=" * 50)
        print("测试获取配置")
        print("=" * 50)
        
        val = cm.get('test.key')
        print(f"test.key = {val}")
        
        # 6. 测试前缀查询
        print("\n" + "=" * 50)
        print("测试前缀查询")
        print("=" * 50)
        
        batch_configs = cm.get_all_with_prefix('batch.')
        print(f"batch. 前缀配置: {batch_configs}")
        
        # 7. 测试历史记录
        print("\n" + "=" * 50)
        print("测试历史记录")
        print("=" * 50)
        
        history = cm.get_history('test.key')
        print(f"test.key 变更历史:")
        for h in history:
            print(f"  {h['timestamp']}: {h['type']} - {h['value']}")
        
        # 8. 测试删除
        print("\n" + "=" * 50)
        print("测试删除")
        print("=" * 50)
        
        cm.delete('test.key')
        cm.delete('test.key2')
        
        for key in ['batch.key1', 'batch.key2', 'batch.key3']:
            cm.delete(key)
        
        time.sleep(1)
        
        print("\n" + "=" * 50)
        print("✅ 所有测试完成！")
        print("=" * 50)
        
    except Exception as e:
        print(f"\n❌ 测试过程中出现错误: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        if cm:
            cm.close()