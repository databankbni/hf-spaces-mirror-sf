from flask import Flask, request, jsonify
from flask_cors import CORS
from datetime import datetime
import json
from database import init_db
import os
from dotenv import load_dotenv
import threading
import time

# Load environment variables from .env file in backend directory
load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

@app.route('/')
def home():
    return jsonify({"message": "Hospital Management System API"})

@app.route('/health')
def health_check():
    return jsonify({"status": "healthy", "timestamp": datetime.now().isoformat()})

# Import and register blueprints after app is created
from patients import patients_bp
from staff import staff_bp
from resources import resources_bp
from appointments import appointments_bp, auto_update_appointment_status
from ai_routes import ai_bp
from auth import auth_bp, init_admin_user
from rooms import rooms_bp

app.register_blueprint(patients_bp)
app.register_blueprint(staff_bp)
app.register_blueprint(resources_bp)
app.register_blueprint(appointments_bp)
app.register_blueprint(ai_bp)
app.register_blueprint(auth_bp)
app.register_blueprint(rooms_bp)

# Background task to periodically update appointment status
def appointment_status_updater():
    while True:
        try:
            updated_count = auto_update_appointment_status()
            if updated_count > 0:
                print(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - Auto-updated {updated_count} appointments to completed status")
            time.sleep(60)  # Check every minute
        except Exception as e:
            print(f"Error in appointment status updater: {str(e)}")
            time.sleep(60)  # Continue even if there's an error

# Initialization logic (Runs at start, even with WSGI servers)
try:
    with app.app_context():
        # Initialize database
        init_db()
        # Initialize admin user
        init_admin_user()
        # Initialize AI service
        from ai_service import initialize_ai_service
        initialize_ai_service()
        # Start the appointment status updater in a background thread
        updater_thread = threading.Thread(target=appointment_status_updater, daemon=True)
        updater_thread.start()
        print("Backend Initialized (DB, Admin, AI, Background Workers)")
except Exception as startup_err:
    print(f"Startup initialization failed: {startup_err}")

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 7860))
    app.run(host='0.0.0.0', port=port)
 