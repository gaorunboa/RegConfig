import pandas as pd
import argparse
import time
from config_manager import ConfigManager
from utils import str_to_python

def upload_from_excel(excel_path, sheet_name='Settings', redis_host='localhost',
                      pg_host='localhost', pg_db='configdb', pg_user='postgres', pg_pass='postgres',
                      namespace='default', group='default'):
    """
    从Excel读取配置并上传到PostgreSQL，同时发布事件到Redis Stream。
    Excel格式：第一列为Parameter，第二列为Value。
    """
    df = pd.read_excel(excel_path, sheet_name=sheet_name, index_col=0)
    config_dict = {}
    for key, row in df.iterrows():
        val = row.iloc[0]  # Value列
        # 如果是字符串，尝试解析为Python对象（如列表）
        if isinstance(val, str):
            val = str_to_python(val)
        config_dict[key] = val

    # 初始化配置管理器
    cm = ConfigManager(
        redis_host=redis_host,
        pg_host=pg_host,
        pg_db=pg_db,
        pg_user=pg_user,
        pg_password=pg_pass
    )
    
    # 批量上传
    cm.set_many(config_dict, description=f'从Excel导入: {excel_path}', 
                namespace=namespace, group=group)
    
    # 等待一下确保事件发布完成
    time.sleep(0.5)
    
    cm.close()
    print(f"✅ 成功上传 {len(config_dict)} 条配置到PostgreSQL并发布到Redis Stream")
    print(f"   命名空间: {namespace}, 分组: {group}")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='从Excel上传配置到数据库')
    parser.add_argument('excel', help='Excel文件路径')
    parser.add_argument('--sheet', default='Settings', help='工作表名称')
    parser.add_argument('--redis-host', default='localhost', help='Redis主机')
    parser.add_argument('--pg-host', default='localhost', help='PostgreSQL主机')
    parser.add_argument('--pg-db', default='configdb', help='PostgreSQL数据库名')
    parser.add_argument('--pg-user', default='postgres', help='PostgreSQL用户')
    parser.add_argument('--pg-pass', default='postgres', help='PostgreSQL密码')
    parser.add_argument('--namespace', default='default', help='命名空间')
    parser.add_argument('--group', default='default', help='分组')
    args = parser.parse_args()

    upload_from_excel(
        excel_path=args.excel,
        sheet_name=args.sheet,
        redis_host=args.redis_host,
        pg_host=args.pg_host,
        pg_db=args.pg_db,
        pg_user=args.pg_user,
        pg_pass=args.pg_pass,
        namespace=args.namespace,
        group=args.group
    )