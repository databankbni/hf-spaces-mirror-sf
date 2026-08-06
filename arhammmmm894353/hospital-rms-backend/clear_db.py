import sqlite3
import os

# Database configuration
DATABASE = 'hospital.db'

def clear_dummy_data():
    """Wipe all data from the database except the system tables if any"""
    if not os.path.exists(DATABASE):
        print(f"Database {DATABASE} does not exist.")
        return

    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()

    try:
        # Tables to clear
        tables = [
            'medications',
            'appointments',
            'resources',
            'patients',
            'users',
            'staff'
        ]

        for table in tables:
            cursor.execute(f"DELETE FROM {table}")
            print(f"Cleared table: {table}")

        conn.commit()
        print("\nAll dummy data has been successfully deleted.")
        print("The database is now ready for real data.")
        print("Note: Run the backend 'app.py' to regenerate the default admin account (admin/admin123).")

    except Exception as e:
        print(f"Error clearing data: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == '__main__':
    clear_dummy_data()
