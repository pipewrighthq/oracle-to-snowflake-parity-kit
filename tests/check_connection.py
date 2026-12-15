"""Quick connection check. Run:  python tests\\check_connection.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_snowflake_tests import load_env, connect  # noqa: E402

load_env()
conn = connect()
cur = conn.cursor()
cur.execute("SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE(), CURRENT_ACCOUNT_NAME()")
user, role, wh, acct = cur.fetchone()
print(f"Connected OK. user={user} role={role} warehouse={wh} account={acct}")
cur.close()
conn.close()
