import os
import logging

logger = logging.getLogger("stackwell-backend.db_production")

def get_database_connection():
    """
    Production connection router.
    Detects if a high-performance PostgreSQL environment variable is present.
    Defaults cleanly to the standard local SQLite vault file for local testing.
    """
    database_url = os.getenv("DATABASE_URL")
    
    if database_url and database_url.startswith("postgres"):
        logger.info("Production Mode: Initiating live connection pool to PostgreSQL cluster.")
        try:
            import psycopg2
            conn = psycopg2.connect(database_url)
            return conn
        except ImportError:
            logger.error("Missing dependency: 'psycopg2' library required for live PostgreSQL connection paths.")
            raise RuntimeError("Database driver allocation fault.")
    else:
        logger.info("Development Mode: Routing data stream to local SQLite vault node.")
        import sqlite3
        from db_schema import DB_PATH
        return sqlite3.connect(DB_PATH)
