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
from utils import str_to_python, python_to_str

class ConfigManager:
    """
    配置管理器，提供类似注册表的键值存储，支持多租户隔离。
    优先从Redis缓存读取，未命中则查询PostgreSQL并回填缓存。
    缓存键格式: {namespace}:{group}:{data_id}
    """
    def __init__(self, redis_host='192.168.10.61', redis_port=6379, redis_db=0, redis_password='Am147258369',
                 pg_host='192.168.10.61', pg_port=5432, pg_db='configdb',
                 pg_user='postgres', pg_password='Am147258369', redis_hash_key='config:all',
                 default_namespace='default', default_group='default'):
        self.redis_hash_key = redis_hash_key
        self.default_namespace = default_namespace
        self.default_group = default_group
        
        # Redis connection
        try:
            self.redis = redis.Redis(
                host=redis_host, 
                port=redis_port, 
                db=redis_db,
                password=redis_password,
                decode_responses=True,
                socket_connect_timeout=5,
                charset='utf-8',
                errors='strict'
            )
            self.redis.ping()
            print("✅ Redis连接成功")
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

    def _make_cache_key(self, data_id, namespace=None, group=None):
        """
        构建Redis缓存键: {namespace}:{group}:{data_id}
        """
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        return f"{ns}:{grp}:{data_id}"

    def _parse_cache_key(self, cache_key):
        """
        解析Redis缓存键，返回 (namespace, group, data_id)
        格式: {namespace}:{group}:{data_id}
        """
        parts = cache_key.split(':', 2)
        if len(parts) == 3:
            return parts[0], parts[1], parts[2]
        return self.default_namespace, self.default_group, cache_key

    def get(self, key, default=None, namespace=None, group=None):
        """
        获取配置值，若不指定 namespace/group 则使用默认值。
        值会自动转换回Python类型（如列表、数字）。
        """
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        cache_key = self._make_cache_key(key, ns, grp)
        
        if not self.redis or not self.pg_conn:
            print("⚠️ 数据库连接未初始化")
            return default
            
        # 1. 从Redis Hash获取
        try:
            val = self.redis.hget(self.redis_hash_key, cache_key)
            if val is not None:
                print(f"✅ Redis缓存命中: {cache_key}")
                return str_to_python(val)
        except Exception as e:
            print(f"⚠️ Redis读取失败: {e}")

        # 2. 从PostgreSQL获取
        try:
            cur = self.pg_conn.cursor()
            cur.execute("SELECT value FROM config WHERE namespace = %s AND group_name = %s AND data_id = %s",
                        (ns, grp, key))
            row = cur.fetchone()
            cur.close()
            if row:
                val = row[0]
                # 回填Redis
                if self.redis:
                    self.redis.hset(self.redis_hash_key, cache_key, val)
                    print(f"✅ Redis缓存回填: {cache_key}")
                return str_to_python(val)
        except Exception as e:
            print(f"⚠️ PostgreSQL读取失败: {e}")

        return default

    def set(self, key, value, description='', namespace=None, group=None):
        """
        设置配置值，同时写入PostgreSQL和Redis。
        """
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        cache_key = self._make_cache_key(key, ns, grp)
        str_value = python_to_str(value)
        
        # 写入PostgreSQL
        try:
            cur = self.pg_conn.cursor()
            cur.execute("""
                INSERT INTO config (namespace, group_name, data_id, value, description, updated_at)
                VALUES (%s, %s, %s, %s, %s, NOW())
                ON CONFLICT ON CONSTRAINT unique_config DO UPDATE
                SET value = EXCLUDED.value, description = EXCLUDED.description, updated_at = NOW()
            """, (ns, grp, key, str_value, description))
            self.pg_conn.commit()
            cur.close()
            print(f"✅ 配置已写入PostgreSQL: {ns}/{grp}/{key} = {value}")
        except Exception as e:
            print(f"❌ PostgreSQL写入失败: {e}")
            return
            
        # 写入Redis
        try:
            self.redis.hset(self.redis_hash_key, cache_key, str_value)
            print(f"✅ 配置已写入Redis: {cache_key} = {value}")
        except Exception as e:
            print(f"❌ Redis写入失败: {e}")

    def set_many(self, mapping, description='', namespace=None, group=None):
        """
        批量设置配置。
        mapping: dict {key: value}
        所有项使用相同的 namespace/group 和 description。
        """
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        
        # 准备批量插入PostgreSQL
        try:
            cur = self.pg_conn.cursor()
            redis_mapping = {}
            for key, value in mapping.items():
                str_value = python_to_str(value)
                cache_key = self._make_cache_key(key, ns, grp)
                
                # PostgreSQL
                cur.execute("""
                    INSERT INTO config (namespace, group_name, data_id, value, description, updated_at)
                    VALUES (%s, %s, %s, %s, %s, NOW())
                    ON CONFLICT ON CONSTRAINT unique_config DO UPDATE
                    SET value = EXCLUDED.value, description = EXCLUDED.description, updated_at = NOW()
                """, (ns, grp, key, str_value, description))
                
                # Redis
                redis_mapping[cache_key] = str_value
                
            self.pg_conn.commit()
            cur.close()
            print(f"✅ 已批量写入PostgreSQL: {len(mapping)} 条配置 (namespace={ns}, group={grp})")
        except Exception as e:
            print(f"❌ PostgreSQL批量写入失败: {e}")
            return
            
        # 批量写入Redis
        try:
            self.redis.hset(self.redis_hash_key, mapping=redis_mapping)
            print(f"✅ 已批量写入Redis: {len(mapping)} 条缓存键")
        except Exception as e:
            print(f"❌ Redis批量写入失败: {e}")

    def delete(self, key, namespace=None, group=None):
        """删除配置项"""
        ns = namespace if namespace is not None else self.default_namespace
        grp = group if group is not None else self.default_group
        cache_key = self._make_cache_key(key, ns, grp)
        
        # 从PostgreSQL删除
        try:
            cur = self.pg_conn.cursor()
            cur.execute("DELETE FROM config WHERE namespace = %s AND group_name = %s AND data_id = %s",
                        (ns, grp, key))
            self.pg_conn.commit()
            cur.close()
            print(f"✅ 已从PostgreSQL删除: {ns}/{grp}/{key}")
        except Exception as e:
            print(f"❌ PostgreSQL删除失败: {e}")
            
        # 从Redis删除
        try:
            self.redis.hdel(self.redis_hash_key, cache_key)
            print(f"✅ 已从Redis删除: {cache_key}")
        except Exception as e:
            print(f"❌ Redis删除失败: {e}")

    def get_all_with_prefix(self, prefix, namespace=None, group=None):
        """
        获取指定前缀的所有配置项，返回字典。
        支持三种模式：
        1. 仅指定prefix: 在所有配置中搜索data_id前缀
        2. 指定namespace+prefix: 在指定namespace下搜索
        3. 指定namespace+group+prefix: 在完整三级路径下搜索
        """
        if not self.redis:
            print("⚠️ Redis连接未初始化")
            return {}
            
        try:
            # 从Redis获取所有配置
            all_config = self.redis.hgetall(self.redis_hash_key)
            result = {}
            
            for cache_key, value in all_config.items():
                ns, grp, data_id = self._parse_cache_key(cache_key)
                
                # 根据指定的namespace/group进行过滤
                if namespace is not None and ns != namespace:
                    continue
                if group is not None and grp != group:
                    continue
                    
                # 检查data_id是否以prefix开头
                if data_id.startswith(prefix):
                    # 返回时仍使用原始data_id作为键，保持API兼容性
                    result[data_id] = str_to_python(value)
                    
            return result
        except Exception as e:
            print(f"⚠️ Redis读取失败: {e}")
            return {}

    def get_all_by_namespace(self, namespace):
        """
        获取指定命名空间下的所有配置
        """
        return self.get_all_with_prefix('', namespace=namespace)

    def get_all_by_group(self, namespace, group):
        """
        获取指定命名空间和分组下的所有配置
        """
        return self.get_all_with_prefix('', namespace=namespace, group=group)

    def clear_cache(self):
        """清空Redis缓存（谨慎使用）"""
        if self.redis:
            self.redis.delete(self.redis_hash_key)
            print("✅ Redis缓存已清空")

    def warmup_cache(self, namespace=None, group=None):
        """
        预热缓存：将数据库中的配置加载到Redis
        如果指定namespace/group，则只加载特定范围的配置
        """
        if not self.pg_conn or not self.redis:
            print("⚠️ 数据库连接未初始化")
            return
            
        try:
            cur = self.pg_conn.cursor()
            
            # 构建查询条件
            query = "SELECT namespace, group_name, data_id, value FROM config"
            params = []
            if namespace is not None and group is not None:
                query += " WHERE namespace = %s AND group_name = %s"
                params = [namespace, group]
            elif namespace is not None:
                query += " WHERE namespace = %s"
                params = [namespace]
                
            cur.execute(query, params)
            rows = cur.fetchall()
            cur.close()
            
            # 批量写入Redis
            redis_mapping = {}
            for ns, grp, data_id, value in rows:
                cache_key = self._make_cache_key(data_id, ns, grp)
                redis_mapping[cache_key] = value
                
            if redis_mapping:
                self.redis.hset(self.redis_hash_key, mapping=redis_mapping)
                print(f"✅ 缓存预热完成: 已加载 {len(redis_mapping)} 条配置")
            else:
                print("⚠️ 没有找到需要预热的配置")
                
        except Exception as e:
            print(f"❌ 缓存预热失败: {e}")

    def close(self):
        """关闭数据库连接"""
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
    print("ConfigManager 多租户隔离测试")
    print("=" * 50)
    
    cm = None
    try:
        # 1. 初始化
        print("\n📡 正在测试数据库连接...")
        cm = ConfigManager()
        
        if not cm.redis or not cm.pg_conn:
            print("\n❌ 数据库连接测试失败！")
            exit(1)
        
        print("\n✅ 所有数据库连接成功！")
        
        # 2. 测试多租户隔离
        print("\n" + "=" * 50)
        print("测试多租户隔离")
        print("=" * 50)
        
        # 在不同namespace/group下设置相同的data_id
        test_configs = [
            ('default', 'default', 'test.key', 'value-default-default', '默认环境'),
            ('dev', 'app1', 'test.key', 'value-dev-app1', '开发环境-app1'),
            ('prod', 'app1', 'test.key', 'value-prod-app1', '生产环境-app1'),
            ('prod', 'app2', 'test.key', 'value-prod-app2', '生产环境-app2'),
        ]
        
        for ns, grp, key, val, desc in test_configs:
            cm.set(key, val, desc, namespace=ns, group=grp)
        
        print("\n📖 验证读取隔离性：")
        for ns, grp, key, expected_val, _ in test_configs:
            val = cm.get(key, namespace=ns, group=grp)
            print(f"  {ns}/{grp}/{key} = {val} (期望: {expected_val})")
            assert val == expected_val, f"隔离性失败: {ns}/{grp}/{key}"
        
        print("\n✅ 多租户隔离测试通过！")
        
        # 3. 测试前缀查询
        print("\n" + "=" * 50)
        print("测试前缀查询功能")
        print("=" * 50)
        
        # 添加一些带前缀的配置
        extra_configs = {
            'database.host': '192.168.1.1',
            'database.port': '5432',
            'redis.host': '192.168.1.2',
            'redis.port': '6379',
        }
        cm.set_many(extra_configs, '测试配置', namespace='prod', group='app1')
        
        # 查询database前缀
        db_configs = cm.get_all_with_prefix('database.', namespace='prod', group='app1')
        print(f"prod/app1 下 database. 前缀配置: {db_configs}")
        
        # 查询所有prod命名空间的配置
        prod_configs = cm.get_all_by_namespace('prod')
        print(f"prod 命名空间所有配置数量: {len(prod_configs)}")
        
        # 4. 测试缓存预热
        print("\n" + "=" * 50)
        print("测试缓存预热")
        print("=" * 50)
        
        cm.clear_cache()
        print("缓存已清空")
        
        # 预热指定范围的缓存
        cm.warmup_cache(namespace='prod', group='app1')
        
        # 验证缓存是否生效
        val = cm.get('database.host', namespace='prod', group='app1')
        print(f"从缓存读取 prod/app1/database.host = {val}")
        
        # 5. 清理测试数据
        print("\n" + "=" * 50)
        print("清理测试数据")
        print("=" * 50)
        
        for ns, grp, key, _, _ in test_configs:
            cm.delete(key, namespace=ns, group=grp)
        
        for key in extra_configs:
            cm.delete(key, namespace='prod', group='app1')
        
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