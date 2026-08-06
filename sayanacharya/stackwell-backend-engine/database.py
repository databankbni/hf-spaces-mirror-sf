import os
import sqlite3
import logging
from datetime import datetime
from typing import Optional

VAULT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vault")
DB_PATH = os.path.join(VAULT_DIR, "stackwell_production.db")
DATABASE_URL = os.getenv("DATABASE_URL")
USE_PG = False  # Will be set to True if PG connection succeeds

# Trial configuration
TRIAL_MAX_DOCS = int(os.getenv("TRIAL_MAX_DOCUMENTS", 10))

logger = logging.getLogger("stackwell-backend.database")

def get_conn():
    global USE_PG
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        import psycopg2
        import traceback
        try:
            conn = psycopg2.connect(db_url, sslmode='require', connect_timeout=10)
            USE_PG = True
            return conn
        except Exception as e:
            logger.warning(f"PostgreSQL connection failed: {e}\n{traceback.format_exc()}")
            USE_PG = False
    os.makedirs(VAULT_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=60, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def P():
    return "%s" if USE_PG else "?"


def init_tables():
    conn = get_conn()
    cur = conn.cursor()
    p = P()

    def sql(text):
        """Return the text with placeholders adjusted per dialect."""
        return text

    if USE_PG:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS merchants (
                tenant_id TEXT PRIMARY KEY,
                company_name TEXT NOT NULL,
                corporate_email TEXT,
                corporate_domain TEXT NOT NULL,
                business_id TEXT NOT NULL UNIQUE,
                country TEXT NOT NULL,
                currency TEXT NOT NULL,
                subscription_tier TEXT NOT NULL,
                trial_expires_at TEXT NOT NULL,
                razorpay_subscription_id TEXT,
                account_status TEXT DEFAULT 'ACTIVE',
                registered_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS reconciliations (
                id SERIAL PRIMARY KEY,
                tenant_id TEXT NOT NULL REFERENCES merchants(tenant_id),
                document_id TEXT NOT NULL UNIQUE,
                counterparty TEXT NOT NULL,
                amount DOUBLE PRECISION NOT NULL,
                utr_string TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                reconciled_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rate_limits (
                id SERIAL PRIMARY KEY,
                ip TEXT NOT NULL,
                timestamp DOUBLE PRECISION NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS active_sessions (
                tenant_id TEXT PRIMARY KEY,
                session_token TEXT NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS api_usage_logs (
                id SERIAL PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                endpoint TEXT NOT NULL,
                ip_address TEXT,
                status_code INTEGER,
                timestamp TIMESTAMPTZ DEFAULT NOW(),
                FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id)
            )
        """)
    else:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS merchants (
                tenant_id TEXT PRIMARY KEY,
                company_name TEXT NOT NULL,
                corporate_email TEXT,
                corporate_domain TEXT NOT NULL,
                business_id TEXT NOT NULL UNIQUE,
                country TEXT NOT NULL,
                currency TEXT NOT NULL,
                subscription_tier TEXT NOT NULL,
                trial_expires_at TEXT NOT NULL,
                razorpay_subscription_id TEXT,
                account_status TEXT DEFAULT 'ACTIVE',
                registered_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS reconciliations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                document_id TEXT NOT NULL UNIQUE,
                counterparty TEXT NOT NULL,
                amount REAL NOT NULL,
                utr_string TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                reconciled_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS rate_limits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ip TEXT NOT NULL,
                timestamp REAL NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS active_sessions (
                tenant_id TEXT PRIMARY KEY,
                session_token TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
    team_members_end = """
            CREATE TABLE IF NOT EXISTS team_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                email TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'member',
                status TEXT NOT NULL DEFAULT 'invited',
                invited_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                joined_at DATETIME,
                FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id),
                UNIQUE(tenant_id, email)
            )
        """
    api_usage_logs = """
            CREATE TABLE IF NOT EXISTS api_usage_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                endpoint TEXT NOT NULL,
                ip_address TEXT,
                status_code INTEGER,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id)
            )
        """
    patch_logs_tbl = """
            CREATE TABLE IF NOT EXISTS patch_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                issue_title TEXT,
                issue_source TEXT,
                fix_applied TEXT,
                success BOOLEAN,
                result TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """
    admin_audit_logs_tbl = """
            CREATE TABLE IF NOT EXISTS admin_audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admin_key_used TEXT,
                action TEXT NOT NULL,
                endpoint TEXT NOT NULL,
                target_id TEXT,
                details TEXT,
                ip_address TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """
    if USE_PG:
        team_members_end = team_members_end.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        team_members_end = team_members_end.replace("DATETIME", "TIMESTAMPTZ")
        api_usage_logs = api_usage_logs.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        api_usage_logs = api_usage_logs.replace("DATETIME", "TIMESTAMPTZ")
        patch_logs_tbl = patch_logs_tbl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        patch_logs_tbl = patch_logs_tbl.replace("DATETIME", "TIMESTAMPTZ")
        admin_audit_logs_tbl = admin_audit_logs_tbl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        admin_audit_logs_tbl = admin_audit_logs_tbl.replace("DATETIME", "TIMESTAMPTZ")
        cur.execute(api_usage_logs)
        cur.execute(patch_logs_tbl)
        cur.execute(admin_audit_logs_tbl)
    else:
        cur.execute(api_usage_logs)
        cur.execute(patch_logs_tbl)
        cur.execute(admin_audit_logs_tbl)
    cur.execute(team_members_end)

    po_tbl = """
        CREATE TABLE IF NOT EXISTS purchase_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id TEXT NOT NULL,
            po_number TEXT NOT NULL,
            vendor TEXT NOT NULL,
            amount REAL NOT NULL,
            description TEXT DEFAULT '',
            status TEXT DEFAULT 'open',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id),
            UNIQUE(tenant_id, po_number)
        )
    """
    match_tbl = """
        CREATE TABLE IF NOT EXISTS po_match_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id TEXT NOT NULL,
            document_id TEXT NOT NULL,
            po_number TEXT,
            match_status TEXT NOT NULL DEFAULT 'no_po',
            amount_match TEXT,
            vendor_match TEXT,
            amount_discrepancy REAL DEFAULT 0,
            matched_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id),
            FOREIGN KEY (document_id) REFERENCES reconciliations (document_id)
        )
    """
    if USE_PG:
        po_tbl = po_tbl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        po_tbl = po_tbl.replace("DATETIME", "TIMESTAMPTZ")
        match_tbl = match_tbl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        match_tbl = match_tbl.replace("DATETIME", "TIMESTAMPTZ")
    cur.execute(po_tbl)
    cur.execute(match_tbl)

    expenses_tbl = """
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id TEXT NOT NULL,
            vendor TEXT NOT NULL,
            amount REAL NOT NULL,
            date TEXT,
            category TEXT DEFAULT '',
            receipt_url TEXT DEFAULT '',
            status TEXT DEFAULT 'extracted',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id)
        )
    """
    if USE_PG:
        expenses_tbl = expenses_tbl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        expenses_tbl = expenses_tbl.replace("DATETIME", "TIMESTAMPTZ")
    cur.execute(expenses_tbl)

    approvals_tbl = """
        CREATE TABLE IF NOT EXISTS approvals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id TEXT NOT NULL,
            item_type TEXT NOT NULL,
            item_id TEXT NOT NULL,
            vendor TEXT DEFAULT '',
            amount REAL DEFAULT 0,
            submitted_by TEXT NOT NULL,
            submitted_by_email TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending',
            rejection_reason TEXT DEFAULT '',
            reviewed_by TEXT DEFAULT '',
            reviewed_at DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id)
        )
    """
    rules_tbl = """
        CREATE TABLE IF NOT EXISTS approval_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id TEXT NOT NULL,
            name TEXT NOT NULL,
            field TEXT NOT NULL,
            operator TEXT NOT NULL,
            value TEXT NOT NULL,
            approver_role TEXT NOT NULL DEFAULT 'admin',
            priority INTEGER DEFAULT 0,
            enabled INTEGER DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id)
        )
    """
    notif_tbl = """
        CREATE TABLE IF NOT EXISTS approval_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id TEXT NOT NULL,
            user_email TEXT NOT NULL,
            approval_id INTEGER,
            notif_type TEXT NOT NULL,
            message TEXT DEFAULT '',
            read INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tenant_id) REFERENCES merchants (tenant_id)
        )
    """
    if USE_PG:
        approvals_tbl = approvals_tbl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        approvals_tbl = approvals_tbl.replace("DATETIME", "TIMESTAMPTZ")
        rules_tbl = rules_tbl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        rules_tbl = rules_tbl.replace("DATETIME", "TIMESTAMPTZ")
        notif_tbl = notif_tbl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        notif_tbl = notif_tbl.replace("DATETIME", "TIMESTAMPTZ")
    cur.execute(approvals_tbl)
    cur.execute(rules_tbl)
    cur.execute(notif_tbl)

    oauth_tbl = """
        CREATE TABLE IF NOT EXISTS oauth_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tenant_id TEXT NOT NULL,
            provider TEXT NOT NULL,
            access_token TEXT NOT NULL,
            refresh_token TEXT,
            token_type TEXT DEFAULT 'Bearer',
            expires_at DATETIME,
            scopes TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(tenant_id, provider)
        )
    """
    if USE_PG:
        oauth_tbl = oauth_tbl.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        oauth_tbl = oauth_tbl.replace("DATETIME", "TIMESTAMPTZ")
    cur.execute(oauth_tbl)

    conn.commit()
    conn.close()

    add_auth_tables()
    add_subscription_columns()

def seed_pilot_merchant():
    conn = get_conn()
    p = P()
    try:
        expiry = "2099-12-31T23:59:59"
        sql_insert = f"""
            INSERT INTO merchants (
                tenant_id, company_name, corporate_domain, business_id,
                country, currency, subscription_tier, trial_expires_at, account_status
            ) VALUES ('MERCH-RABYTE-001', 'Rabyte Technologies Private Limited', 'rabyte.in',
                       '27AAPCR1234M1Z5', 'India', 'INR', 'DOMESTIC_MONTHLY', {p}, 'ACTIVE')
        """
        if USE_PG:
            conn.execute(sql_insert + " ON CONFLICT (business_id) DO NOTHING", (expiry,))
        else:
            conn.execute(sql_insert.replace("ON CONFLICT (business_id) DO NOTHING", "OR IGNORE"), (expiry,))
        conn.commit()
    except Exception:
        pass
    finally:
        conn.close()

def schedule_account_deletion(tenant_id: str, email: str):
    conn = get_conn()
    p = P()
    now = datetime.now()
    deletion_date = now.replace(day=now.day + 7).isoformat()
    conn.execute(f"""
        UPDATE merchants SET
            account_status = 'PENDING_DELETION',
            subscription_status = 'cancelled',
            cancellation_reason = 'User requested deletion',
            cancelled_at = {p},
            updated_at = {p}
        WHERE tenant_id = {p}
    """, (deletion_date, now.isoformat(), tenant_id))
    conn.execute("DELETE FROM team_members WHERE tenant_id = {p}", (tenant_id,))
    conn.execute("DELETE FROM api_keys WHERE tenant_id = {p}", (tenant_id,))
    conn.execute("DELETE FROM api_usage_logs WHERE tenant_id = {p}", (tenant_id,))
    conn.commit()
    conn.close()


# ── Rate limiter ──

def rate_limit_check(ip: str, max_per_minute: int = 5) -> bool:
    now = datetime.now().timestamp()
    cutoff = now - 60.0
    conn = get_conn()
    p = P()
    try:
        conn.execute(f"DELETE FROM rate_limits WHERE timestamp < {p}", (cutoff,))
        row = conn.execute(f"SELECT COUNT(*) FROM rate_limits WHERE ip = {p}", (ip,)).fetchone()
        count = row[0]
        if count >= max_per_minute:
            return False
        conn.execute(f"INSERT INTO rate_limits (ip, timestamp) VALUES ({p}, {p})", (ip, now))
        conn.commit()
        return True
    except Exception as e:
        logger.warning(f"rate_limit_check error: {e}")
        conn.rollback()
        return True  # Allow on error to avoid blocking users
    finally:
        conn.close()


# ── Sessions ──

def get_merchant_subscription(tenant_id: str) -> Optional[str]:
    conn = get_conn()
    p = P()
    cur = conn.execute(f"SELECT razorpay_subscription_id FROM merchants WHERE tenant_id = {p}", (tenant_id,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None


def get_active_session(tenant_id: str) -> Optional[str]:
    conn = get_conn()
    p = P()
    cur = conn.execute(f"SELECT session_token FROM active_sessions WHERE tenant_id = {p}", (tenant_id,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None


def upsert_session(tenant_id: str, session_token: str):
    conn = get_conn()
    p = P()
    upsert = (
        f"ON CONFLICT (tenant_id) DO UPDATE SET session_token = EXCLUDED.session_token"
        if USE_PG else
        f"ON CONFLICT(tenant_id) DO UPDATE SET session_token = excluded.session_token"
    )
    conn.execute(f"""
        INSERT INTO active_sessions (tenant_id, session_token)
        VALUES ({p}, {p}) {upsert}
    """, (tenant_id, session_token))
    conn.commit()
    conn.close()


# ── Merchants ──

def get_merchant(tenant_id: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT account_status, trial_expires_at, razorpay_subscription_id
        FROM merchants WHERE tenant_id = {p}
    """, (tenant_id,))
    row = cur.fetchone()
    conn.close()
    return row


def get_merchant_by_email(email: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT tenant_id, company_name, corporate_email, subscription_tier, account_status
        FROM merchants WHERE corporate_email = {p}
    """, (email,))
    row = cur.fetchone()
    conn.close()
    return row


def get_merchant_info(tenant_id: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT company_name, corporate_email, country, subscription_tier, trial_expires_at
        FROM merchants WHERE tenant_id = {p}
    """, (tenant_id,))
    row = cur.fetchone()
    conn.close()
    return row


def insert_merchant(tenant_id: str, company_name: str, email: str, domain: str,
                    business_id: str, country: str, currency: str,
                    tier: str, trial_expiry: str):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        INSERT INTO merchants (
            tenant_id, company_name, corporate_email, corporate_domain, business_id,
            country, currency, subscription_tier, trial_expires_at, account_status
        ) VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, 'ACTIVE')
    """, (tenant_id, company_name, email, domain, business_id, country, currency, tier, trial_expiry))
    conn.commit()
    conn.close()


def update_merchant_subscription(tenant_id: str, sub_id: str):
    conn = get_conn()
    p = P()
    conn.execute(f"UPDATE merchants SET razorpay_subscription_id = {p} WHERE tenant_id = {p}",
                 (sub_id, tenant_id))
    conn.commit()
    conn.close()


def anonymize_merchant(tenant_id: str):
    conn = get_conn()
    p = P()
    now = datetime.now().isoformat()
    deleted_email = f"deleted-{tenant_id[:8]}@deleted.stackwell"
    conn.execute(f"""
        UPDATE merchants SET
            company_name = 'DELETED',
            corporate_email = {p},
            corporate_domain = 'deleted',
            business_id = {p},
            country = 'XX',
            currency = 'XXX',
            subscription_tier = 'DELETED',
            trial_expires_at = '2000-01-01',
            razorpay_subscription_id = NULL,
            account_status = 'DELETED',
            subscription_status = 'deleted',
            pause_until = NULL,
            cancellation_reason = 'Account deleted by user',
            cancelled_at = {p},
            updated_at = {p}
        WHERE tenant_id = {p}
    """, (deleted_email, f"DELETED-{tenant_id}", now, now, tenant_id))
    conn.commit()
    conn.close()
    return True


def update_merchant_status(tenant_id: str, status: str):
    conn = get_conn()
    p = P()
    conn.execute(f"UPDATE merchants SET account_status = {p} WHERE tenant_id = {p}",
                 (status, tenant_id))
    conn.commit()
    conn.close()


# ── Reconciliations ──

def get_merchant_domain(tenant_id: str) -> str:
    conn = get_conn()
    p = P()
    cur = conn.execute(f"SELECT corporate_domain FROM merchants WHERE tenant_id = {p}", (tenant_id,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else ""

def count_domain_reconciliations(tenant_id: str) -> int:
    conn = get_conn()
    p = P()
    domain = get_merchant_domain(tenant_id)
    if not domain:
        cur = conn.execute(f"SELECT COUNT(*) FROM reconciliations WHERE tenant_id = {p}", (tenant_id,))
        count = cur.fetchone()[0]
        conn.close()
        return count
    cur = conn.execute(f"SELECT COUNT(*) FROM reconciliations r JOIN merchants m ON r.tenant_id = m.tenant_id WHERE m.corporate_domain = {p}", (domain,))
    count = cur.fetchone()[0]
    conn.close()
    return count


def insert_reconciliation(tenant_id: str, document_id: str, counterparty: str,
                           amount: float, utr_string: str):
    conn = get_conn()
    p = P()
    if USE_PG:
        conn.execute(f"""
            INSERT INTO reconciliations (tenant_id, document_id, counterparty, amount, utr_string, status)
            VALUES ({p}, {p}, {p}, {p}, {p}, 'RECONCILED')
            ON CONFLICT (document_id) DO NOTHING
        """, (tenant_id, document_id, counterparty, amount, utr_string))
    else:
        conn.execute(f"""
            INSERT OR IGNORE INTO reconciliations (tenant_id, document_id, counterparty, amount, utr_string, status, reconciled_at)
            VALUES ({p}, {p}, {p}, {p}, {p}, 'RECONCILED', {p})
        """, (tenant_id, document_id, counterparty, amount, utr_string, datetime.now().isoformat()))
    conn.commit()
    conn.close()


def get_reconciliation(document_id: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT counterparty, amount, utr_string FROM reconciliations WHERE document_id = {p}
    """, (document_id,))
    row = cur.fetchone()
    conn.close()
    return row

def get_reconciliations_for_merchant(tenant_id: str, search: str = "", date_from: str = "", date_to: str = "", status: str = "", limit: int = 100, offset: int = 0):
    conn = get_conn()
    p = P()
    params = [tenant_id]
    sql = f"""
        SELECT r.document_id, r.counterparty, r.amount, r.utr_string, r.status, r.reconciled_at,
               COALESCE(m.match_status, 'no_po') as match_status,
               COALESCE(m.po_number, '') as po_number,
               COALESCE(m.amount_match, '') as amount_match,
               COALESCE(m.vendor_match, '') as vendor_match,
               COALESCE(m.amount_discrepancy, 0) as amount_discrepancy
        FROM reconciliations r
        LEFT JOIN po_match_results m ON r.document_id = m.document_id
        WHERE r.tenant_id = {p}
    """
    if search:
        sql += f" AND (r.counterparty LIKE {p} OR r.document_id LIKE {p})"
        params.extend([f"%{search}%", f"%{search}%"])
    if date_from:
        sql += f" AND r.reconciled_at >= {p}"
        params.append(date_from)
    if date_to:
        sql += f" AND r.reconciled_at <= {p}"
        params.append(date_to)
    if status:
        if status == "pending":
            sql += f" AND (r.status IS NULL OR r.status = '')"
        else:
            sql += f" AND r.status = {p}"
            params.append(status)
    sql += " ORDER BY r.reconciled_at DESC"
    sql += f" LIMIT {p} OFFSET {p}"
    params.extend([limit, offset])
    cur = conn.execute(sql, tuple(params))
    rows = cur.fetchall()
    sql_count = f"SELECT COUNT(*) FROM reconciliations r WHERE r.tenant_id = {p}"
    count_params = [tenant_id]
    if search:
        sql_count += f" AND (r.counterparty LIKE {p} OR r.document_id LIKE {p})"
        count_params.extend([f"%{search}%", f"%{search}%"])
    if date_from:
        sql_count += f" AND r.reconciled_at >= {p}"
        count_params.append(date_from)
    if date_to:
        sql_count += f" AND r.reconciled_at <= {p}"
        count_params.append(date_to)
    if status:
        if status == "pending":
            sql_count += f" AND (r.status IS NULL OR r.status = '')"
        else:
            sql_count += f" AND r.status = {p}"
            count_params.append(status)
    cur2 = conn.execute(sql_count, tuple(count_params))
    total = cur2.fetchone()[0]
    conn.close()
    return rows, total

def insert_team_member(tenant_id: str, email: str, role: str = "member"):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        INSERT OR IGNORE INTO team_members (tenant_id, email, role, status)
        VALUES ({p}, {p}, {p}, 'invited')
    """, (tenant_id, email, role))
    conn.commit()
    conn.close()

def get_team_members(tenant_id: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT id, email, role, status, invited_at, joined_at
        FROM team_members WHERE tenant_id = {p}
        ORDER BY invited_at DESC
    """, (tenant_id,))
    rows = cur.fetchall()
    conn.close()
    return rows

def remove_team_member(member_id: int):
    conn = get_conn()
    p = P()
    conn.execute(f"DELETE FROM team_members WHERE id = {p}", (member_id,))
    conn.commit()
    conn.close()

def update_team_member_status(member_id: int, status: str):
    conn = get_conn()
    p = P()
    conn.execute(f"UPDATE team_members SET status = {p}, joined_at = CURRENT_TIMESTAMP WHERE id = {p}", (status, member_id))
    conn.commit()
    conn.close()

def insert_po(tenant_id: str, po_number: str, vendor: str, amount: float, description: str = ""):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        INSERT OR IGNORE INTO purchase_orders (tenant_id, po_number, vendor, amount, description)
        VALUES ({p}, {p}, {p}, {p}, {p})
    """, (tenant_id, po_number, vendor, amount, description))
    conn.commit()
    conn.close()

def get_pos(tenant_id: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT id, po_number, vendor, amount, description, status, created_at
        FROM purchase_orders WHERE tenant_id = {p}
        ORDER BY created_at DESC
    """, (tenant_id,))
    rows = cur.fetchall()
    conn.close()
    return rows

def get_pos_by_vendor(tenant_id: str, vendor: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT po_number, vendor, amount FROM purchase_orders
        WHERE tenant_id = {p} AND LOWER(vendor) LIKE {p} AND status = 'open'
        ORDER BY created_at DESC
    """, (tenant_id, f"%{vendor.lower()}%"))
    rows = cur.fetchall()
    conn.close()
    return rows

def insert_po_match(tenant_id: str, document_id: str, po_number: str, match_status: str, amount_match: str, vendor_match: str, amount_discrepancy: float = 0):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        INSERT OR REPLACE INTO po_match_results (tenant_id, document_id, po_number, match_status, amount_match, vendor_match, amount_discrepancy, matched_at)
        VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})
    """, (tenant_id, document_id, po_number, match_status, amount_match, vendor_match, amount_discrepancy, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def get_po_match_for_invoice(document_id: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT po_number, match_status, amount_match, vendor_match, amount_discrepancy
        FROM po_match_results WHERE document_id = {p}
    """, (document_id,))
    row = cur.fetchone()
    conn.close()
    return row

def insert_expense(tenant_id: str, vendor: str, amount: float, date: str = "", category: str = "", receipt_url: str = ""):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        INSERT INTO expenses (tenant_id, vendor, amount, date, category, receipt_url)
        VALUES ({p}, {p}, {p}, {p}, {p}, {p})
    """, (tenant_id, vendor, amount, date, category, receipt_url))
    conn.commit()
    conn.close()

def get_expenses(tenant_id: str, limit: int = 50, offset: int = 0):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT id, vendor, amount, date, category, receipt_url, status, created_at
        FROM expenses WHERE tenant_id = {p}
        ORDER BY created_at DESC
        LIMIT {p} OFFSET {p}
    """, (tenant_id, limit, offset))
    rows = cur.fetchall()
    cur2 = conn.execute(f"SELECT COUNT(*) FROM expenses WHERE tenant_id = {p}", (tenant_id,))
    total = cur2.fetchone()[0]
    conn.close()
    return rows, total

def insert_approval(tenant_id: str, item_type: str, item_id: str, vendor: str, amount: float, submitted_by: str, submitted_by_email: str = ""):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        INSERT INTO approvals (tenant_id, item_type, item_id, vendor, amount, submitted_by, submitted_by_email)
        VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})
    """, (tenant_id, item_type, item_id, vendor, amount, submitted_by, submitted_by_email))
    conn.commit()
    conn.close()

def get_approvals(tenant_id: str, status: str = "pending"):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT id, item_type, item_id, vendor, amount, submitted_by, submitted_by_email, status, rejection_reason, reviewed_by, reviewed_at, created_at
        FROM approvals WHERE tenant_id = {p} AND status = {p}
        ORDER BY created_at DESC
    """, (tenant_id, status))
    rows = cur.fetchall()
    conn.close()
    return rows

def update_approval_status(approval_id: int, status: str, reviewed_by: str, rejection_reason: str = ""):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        UPDATE approvals SET status = {p}, reviewed_by = {p}, reviewed_at = CURRENT_TIMESTAMP, rejection_reason = {p}
        WHERE id = {p}
    """, (status, reviewed_by, rejection_reason, approval_id))
    conn.commit()
    conn.close()

def get_approval_rules(tenant_id: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT id, name, field, operator, value, approver_role, priority, enabled, created_at
        FROM approval_rules WHERE tenant_id = {p} ORDER BY priority ASC
    """, (tenant_id,))
    rows = cur.fetchall()
    conn.close()
    return rows

def insert_approval_rule(tenant_id: str, name: str, field: str, operator: str, value: str, approver_role: str = "admin", priority: int = 0):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        INSERT INTO approval_rules (tenant_id, name, field, operator, value, approver_role, priority)
        VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p})
    """, (tenant_id, name, field, operator, value, approver_role, priority))
    conn.commit()
    conn.close()

def delete_approval_rule(rule_id: int):
    conn = get_conn()
    connector = P()
    conn.execute(f"DELETE FROM approval_rules WHERE id = {connector}", (rule_id,))
    conn.commit()
    conn.close()

def get_unread_notifications(tenant_id: str, user_email: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT id, approval_id, notif_type, message, read, created_at
        FROM approval_notifications WHERE tenant_id = {p} AND user_email = {p} AND read = 0
        ORDER BY created_at DESC
    """, (tenant_id, user_email))
    rows = cur.fetchall()
    conn.close()
    return rows

def insert_notification(tenant_id: str, user_email: str, approval_id: int, notif_type: str, message: str):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        INSERT INTO approval_notifications (tenant_id, user_email, approval_id, notif_type, message)
        VALUES ({p}, {p}, {p}, {p}, {p})
    """, (tenant_id, user_email, approval_id, notif_type, message))
    conn.commit()
    conn.close()

def mark_notifications_read(tenant_id: str, user_email: str):
    conn = get_conn()
    p = P()
    conn.execute(f"UPDATE approval_notifications SET read = 1 WHERE tenant_id = {p} AND user_email = {p}", (tenant_id, user_email))
    conn.commit()
    conn.close()

def get_team_member_role(tenant_id: str, email: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"SELECT role FROM team_members WHERE tenant_id = {p} AND email = {p}", (tenant_id, email))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None

def log_admin_action(admin_key: str, action: str, endpoint: str, target_id: str = "", details: str = "", ip: str = ""):
    conn = get_conn()
    p = P()
    conn.execute(f"""
        INSERT INTO admin_audit_logs (admin_key_used, action, endpoint, target_id, details, ip_address)
        VALUES ({p}, {p}, {p}, {p}, {p}, {p})
    """, (admin_key[:16] if admin_key else "none", action, endpoint, target_id, details[:500], ip))
    conn.commit()
    conn.close()

def get_admin_stats() -> dict:
    conn = get_conn()
    cur = conn.execute("SELECT COUNT(*) FROM merchants")
    total_users = cur.fetchone()[0]
    cur = conn.execute("SELECT COUNT(*) FROM reconciliations")
    total_invoices = cur.fetchone()[0]
    cur = conn.execute("SELECT COUNT(*) FROM merchants WHERE razorpay_subscription_id IS NOT NULL AND razorpay_subscription_id NOT LIKE 'sub_mock_%'")
    active_subs = cur.fetchone()[0]
    cur = conn.execute("SELECT COUNT(*) FROM merchants WHERE account_status = 'TRIAL_EXPIRED'")
    expired_trials = cur.fetchone()[0]
    cur = conn.execute("SELECT COUNT(*) FROM merchants WHERE account_status = 'CANCELLED'")
    cancelled = cur.fetchone()[0]
    conn.close()
    return {
        "total_users": total_users,
        "total_invoices": total_invoices,
        "active_subscriptions": active_subs,
        "expired_trials": expired_trials,
        "cancelled": cancelled,
    }

def add_auth_tables():
    conn = get_conn()
    p = P()
    try:
        if USE_PG:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS auth_audit_logs (
                    id SERIAL PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    email TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'SUCCESS',
                    ip_address TEXT DEFAULT '',
                    details TEXT DEFAULT '',
                    timestamp TIMESTAMPTZ DEFAULT NOW()
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS email_confirmations (
                    id SERIAL PRIMARY KEY,
                    email TEXT NOT NULL,
                    token TEXT NOT NULL UNIQUE,
                    confirmed INTEGER DEFAULT 0,
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    confirmed_at TIMESTAMPTZ
                )
            """)
        else:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS auth_audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    email TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'SUCCESS',
                    ip_address TEXT DEFAULT '',
                    details TEXT DEFAULT '',
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS email_confirmations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL,
                    token TEXT NOT NULL UNIQUE,
                    confirmed INTEGER DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    confirmed_at DATETIME
                )
            """)
        conn.commit()
    except Exception:
        pass
    conn.close()

def add_subscription_columns():
    conn = get_conn()
    for col in ["subscription_status", "pause_until", "cancellation_reason", "cancelled_at", "updated_at", "subscription_gateway", "provisioned_at", "provisioned_tier"]:
        try:
            conn.execute(f"ALTER TABLE merchants ADD COLUMN {col} TEXT")
        except Exception:
            pass
    for col in ["api_key", "api_key_created_at", "api_key_last_used"]:
        try:
            conn.execute(f"ALTER TABLE merchants ADD COLUMN {col} TEXT")
        except Exception:
            pass
    for col in ["api_key_ip_whitelist", "api_key_expires_at"]:
        try:
            conn.execute(f"ALTER TABLE merchants ADD COLUMN {col} TEXT")
        except Exception:
            pass
    for col in ["email_opt_out"]:
        try:
            conn.execute(f"ALTER TABLE merchants ADD COLUMN {col} INTEGER DEFAULT 0")
        except Exception:
            pass
    # Trial invoice counter
    try:
        conn.execute("ALTER TABLE merchants ADD COLUMN total_trial_invoices_processed INTEGER DEFAULT 0")
    except Exception:
        pass
    conn.close()

def upsert_oauth_token(tenant_id: str, provider: str, access_token: str, refresh_token: str = None, expires_at: str = None, scopes: str = None):
    conn = get_conn()
    p = P()
    if USE_PG:
        cur = conn.execute(f"""
            INSERT INTO oauth_tokens (tenant_id, provider, access_token, refresh_token, expires_at, scopes, updated_at)
            VALUES ({p}, {p}, {p}, {p}, {p}, {p}, NOW())
            ON CONFLICT (tenant_id, provider) DO UPDATE SET
                access_token = EXCLUDED.access_token,
                refresh_token = EXCLUDED.refresh_token,
                expires_at = EXCLUDED.expires_at,
                scopes = EXCLUDED.scopes,
                updated_at = NOW()
        """, (tenant_id, provider, access_token, refresh_token, expires_at, scopes))
    else:
        conn.execute(f"""
            INSERT INTO oauth_tokens (tenant_id, provider, access_token, refresh_token, expires_at, scopes, updated_at)
            VALUES ({p}, {p}, {p}, {p}, {p}, {p}, CURRENT_TIMESTAMP)
            ON CONFLICT(tenant_id, provider) DO UPDATE SET
                access_token = excluded.access_token,
                refresh_token = excluded.refresh_token,
                expires_at = excluded.expires_at,
                scopes = excluded.scopes,
                updated_at = CURRENT_TIMESTAMP
        """, (tenant_id, provider, access_token, refresh_token, expires_at, scopes))
    conn.commit()
    conn.close()

def get_oauth_token(tenant_id: str, provider: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"SELECT * FROM oauth_tokens WHERE tenant_id = {p} AND provider = {p}", (tenant_id, provider))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def get_oauth_providers(tenant_id: str):
    conn = get_conn()
    p = P()
    cur = conn.execute(f"SELECT provider FROM oauth_tokens WHERE tenant_id = {p}", (tenant_id,))
    rows = cur.fetchall()
    conn.close()
    return [r[0] if isinstance(r, tuple) else r["provider"] for r in rows]

def delete_oauth_token(tenant_id: str, provider: str):
    conn = get_conn()
    p = P()
    conn.execute(f"DELETE FROM oauth_tokens WHERE tenant_id = {p} AND provider = {p}", (tenant_id, provider))
    conn.commit()
    conn.close()


def init_database():
    """Initialize all database tables and columns."""
    init_tables()
    add_subscription_columns()
    # Ensure trial counter column exists
    conn = get_conn()
    try:
        conn.execute("ALTER TABLE merchants ADD COLUMN total_trial_invoices_processed INTEGER DEFAULT 0")
    except Exception:
        pass
    conn.close()
    logger.info("Database initialized successfully")


# ── Trial Invoice Counter ──

def get_trial_invoices_processed(tenant_id: str) -> int:
    """Get total trial invoices processed across all tabs."""
    conn = get_conn()
    p = P()
    cur = conn.execute(f"SELECT total_trial_invoices_processed FROM merchants WHERE tenant_id = {p}", (tenant_id,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row and row[0] is not None else 0


def increment_trial_invoices_processed(tenant_id: str, count: int):
    """Increment the global trial invoice counter."""
    conn = get_conn()
    p = P()
    conn.execute(f"""
        UPDATE merchants 
        SET total_trial_invoices_processed = COALESCE(total_trial_invoices_processed, 0) + {p}
        WHERE tenant_id = {p}
    """, (count, tenant_id))
    conn.commit()
    conn.close()


def check_trial_limit(tenant_id: str, requested: int) -> tuple[bool, int, int]:
    """
    Check if tenant can process `requested` more invoices.
    Returns: (allowed, used, remaining)
    """
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT total_trial_invoices_processed, razorpay_subscription_id, account_status
        FROM merchants WHERE tenant_id = {p}
    """, (tenant_id,))
    row = cur.fetchone()
    conn.close()
    
    if not row:
        return False, 0, 0
    
    used = row[0] if row[0] is not None else 0
    rzp_sub = row[1]
    status = row[2]
    
    # Paid subscribers have no limit
    if rzp_sub and not rzp_sub.startswith("sub_mock_"):
        return True, used, 999999
    
    if status == "TRIAL_EXPIRED":
        return False, used, 0
    
    remaining = max(0, TRIAL_MAX_DOCS - used)
    allowed = requested <= remaining
    
    return allowed, used, remaining


def get_trial_usage(tenant_id: str) -> dict:
    """Get detailed trial usage info."""
    conn = get_conn()
    p = P()
    cur = conn.execute(f"""
        SELECT total_trial_invoices_processed, razorpay_subscription_id, account_status, trial_expires_at
        FROM merchants WHERE tenant_id = {p}
    """, (tenant_id,))
    row = cur.fetchone()
    conn.close()
    
    if not row:
        return {"used": 0, "limit": TRIAL_MAX_DOCS, "remaining": TRIAL_MAX_DOCS, "is_trial": True}
    
    used = row[0] if row[0] is not None else 0
    rzp_sub = row[1]
    status = row[2]
    is_trial = not (rzp_sub and not rzp_sub.startswith("sub_mock_"))
    
    if is_trial:
        remaining = max(0, TRIAL_MAX_DOCS - used)
    else:
        remaining = 999999
    
    return {
        "used": used,
        "limit": TRIAL_MAX_DOCS,
        "remaining": remaining,
        "is_trial": is_trial,
        "status": status,
        "trial_expires_at": row[3]
    }


# PDF splitting for multi-invoice PDFs

def split_multi_invoice_pdf(file_bytes: bytes, filename: str, max_invoices: int = 10) -> list[tuple[bytes, str]]:
    """
    Split a multi-invoice PDF into individual invoice PDFs.
    Simple heuristic: each page = one invoice.
    Non-PDF files are returned as-is (single item).
    Returns list of (bytes, filename) tuples (max max_invoices).
    """
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext != "pdf":
        return [(file_bytes, filename)]

    try:
        from PyPDF2 import PdfReader, PdfWriter
        import io
        
        reader = PdfReader(io.BytesIO(file_bytes))
        total_pages = len(reader.pages)
        
        if total_pages <= 1:
            return [(file_bytes, filename)]
        
        invoices = []
        base, ext = os.path.splitext(filename)
        for i in range(min(total_pages, max_invoices)):
            writer = PdfWriter()
            writer.add_page(reader.pages[i])
            output = io.BytesIO()
            writer.write(output)
            inv_name = f"{base}_p{i+1}{ext}"
            invoices.append((output.getvalue(), inv_name))
        
        return invoices
    except Exception as e:
        logger.warning(f"PDF splitting failed: {e}")
        return [(file_bytes, filename)]
