import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import init_tables, seed_pilot_merchant

logger = logging.getLogger("stackwell-backend.db_schema")

def init_database():
    logger.info("Synchronizing relational database schema configurations...")
    init_tables()
    seed_pilot_merchant()
    logger.info("Database schemas successfully compiled and aligned with auth parameters.")

if __name__ == "__main__":
    init_database()
