# fix_encoding.py
import psycopg2

def check_and_fix_encoding():
    """检查并修复数据库编码问题"""
    
    conn = psycopg2.connect(
        host='192.168.10.61',
        port=5432,
        dbname='configdb',
        user='postgres',
        password='Am147258369'
    )
    
    cur = conn.cursor()
    
    # 检查数据库编码
    cur.execute("SHOW server_encoding;")
    server_encoding = cur.fetchone()
    print(f"服务器编码: {server_encoding[0]}")
    
    cur.execute("SHOW client_encoding;")
    client_encoding = cur.fetchone()
    print(f"客户端编码: {client_encoding[0]}")
    
    # 检查config表的数据是否有编码问题
    cur.execute("""
        SELECT data_id, namespace, group_name 
        FROM config 
        WHERE data_id ~ '[^\x00-\x7F]' 
           OR namespace ~ '[^\x00-\x7F]' 
           OR group_name ~ '[^\x00-\x7F]';
    """)
    
    problematic_rows = cur.fetchall()
    if problematic_rows:
        print(f"发现 {len(problematic_rows)} 行包含非ASCII字符:")
        for row in problematic_rows:
            print(f"  data_id: {row[0]}, namespace: {row[1]}, group: {row[2]}")
    
    # 修复数据库编码设置
    cur.execute("ALTER DATABASE configdb SET client_encoding TO 'UTF8';")
    print("已设置数据库默认客户端编码为UTF8")
    
    conn.commit()
    cur.close()
    conn.close()

if __name__ == "__main__":
    check_and_fix_encoding()