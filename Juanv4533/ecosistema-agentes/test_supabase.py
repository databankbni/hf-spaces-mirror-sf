import os
import sys
sys.path.insert(0, '/home/juanvalbuena287/.openclaw/workspace')
from database_client import log_event
from supabase import create_client
import datetime

def test_supabase():
    print("Testing Supabase integration...")
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        print("ERROR: Missing Supabase credentials")
        return
    supabase = create_client(url, key)
    # Insert a test log via log_event
    log_event(
        agent_name="test_agent",
        endpoint="/test",
        status_code=200,
        log_content="Test log entry from integration test",
        metadata={"test": True, "timestamp": datetime.datetime.utcnow().isoformat()}
    )
    print("log_event called.")
    # Wait a moment for write
    import time
    time.sleep(1)
    # Try to fetch recent = supabase.table('agent_logs').select('*').eq('agent_name', 'test_agent').order('timestamp', desc=True).limit(1).execute()
    # Actually the supabase-py syntax: table(...).select(...).eq(...).order(...).limit(...).execute()
    result = supabase.table('agent_logs').select('*').eq('agent_name', 'test_agent').order('timestamp', desc=True).limit(1).execute()
    print("Query result:", result)
    if hasattr(result, 'data') and result.data:
        print("SUCCESS: Found inserted row:", result.data[0])
    else:
        print("WARNING: No data returned; maybe insert failed or table empty.")
        # Also check if any error in result
        if hasattr(result, 'error'):
            print("Error:", result.error)

if __name__ == "__main__":
    test_supabase()