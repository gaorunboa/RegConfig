# test_pg_connection.py
import sys
import os

print("=" * 50)
print("PostgreSQL Connection Diagnostic")
print("=" * 50)

# Print system info
print(f"Python version: {sys.version}")
print(f"System encoding: {sys.getfilesystemencoding()}")
print(f"Default encoding: {sys.getdefaultencoding() if hasattr(sys, 'getdefaultencoding') else 'utf-8'}")
print(f"Platform: {sys.platform}")

# Connection parameters
pg_host = '192.168.10.61'
pg_port = 5432
pg_db = 'configdb'
pg_user = 'postgres'
pg_password = 'Am147258369'

print("\nConnection parameters:")
print(f"  host: {pg_host}")
print(f"  port: {pg_port}")
print(f"  database: {pg_db}")
print(f"  user: {pg_user}")
print(f"  password: {'*' * len(pg_password)}")

# Try to import psycopg2
try:
    import psycopg2
    print("\n✅ psycopg2 imported successfully")
    print(f"psycopg2 version: {psycopg2.__version__}")
except Exception as e:
    print(f"\n❌ Failed to import psycopg2: {e}")
    sys.exit(1)

# Try to connect with different methods
print("\n" + "=" * 50)
print("Attempting connections...")
print("=" * 50)

# Method 1: Simple connection
print("\nMethod 1: Simple connection with parameters")
try:
    conn = psycopg2.connect(
        host=pg_host,
        port=pg_port,
        dbname=pg_db,
        user=pg_user,
        password=pg_password
    )
    print("✅ Connection successful!")
    conn.close()
except Exception as e:
    print(f"❌ Failed: {type(e).__name__}: {e}")
    if hasattr(e, 'args'):
        print(f"  Error args: {e.args}")

# Method 2: With connection string (ASCII only)
print("\nMethod 2: Connection string (ASCII only)")
try:
    # Create connection string with only ASCII characters
    dsn = f"host={pg_host} port={pg_port} dbname={pg_db} user={pg_user} password={pg_password}"
    print(f"DSN: {dsn}")
    conn = psycopg2.connect(dsn)
    print("✅ Connection successful!")
    conn.close()
except Exception as e:
    print(f"❌ Failed: {type(e).__name__}: {e}")
    if hasattr(e, 'args'):
        print(f"  Error args: {e.args}")

# Method 3: Using libpq environment variables
print("\nMethod 3: Using environment variables")
try:
    # Set environment variables
    os.environ['PGHOST'] = pg_host
    os.environ['PGPORT'] = str(pg_port)
    os.environ['PGDATABASE'] = pg_db
    os.environ['PGUSER'] = pg_user
    os.environ['PGPASSWORD'] = pg_password
    os.environ['PGCLIENTENCODING'] = 'UTF8'
    
    conn = psycopg2.connect()
    print("✅ Connection successful!")
    conn.close()
except Exception as e:
    print(f"❌ Failed: {type(e).__name__}: {e}")
    if hasattr(e, 'args'):
        print(f"  Error args: {e.args}")

print("\n" + "=" * 50)
print("Diagnostic complete")
print("=" * 50)