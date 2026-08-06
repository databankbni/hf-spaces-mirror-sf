from flask import Blueprint, request, jsonify
from database import get_db_connection
import uuid
import hashlib
import secrets
import jwt
import datetime
import os
from functools import wraps

auth_bp = Blueprint('auth', __name__)

# Secret key for JWT
SECRET_KEY = os.environ.get('JWT_SECRET_KEY', secrets.token_hex(32))

# Password hashing function
def hash_password(password):
    """Hash a password using SHA-256"""
    salt = secrets.token_hex(16)
    pwdhash = hashlib.sha256(salt.encode() + password.encode()).hexdigest()
    return f"{salt}${pwdhash}"

def verify_password(stored_password, provided_password):
    """Verify a password against its hash"""
    salt, stored_hash = stored_password.split('$')
    pwdhash = hashlib.sha256(salt.encode() + provided_password.encode()).hexdigest()
    return pwdhash == stored_hash

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        if 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            if auth_header.startswith('Bearer '):
                token = auth_header.split(' ')[1]
        
        if not token:
            return jsonify({'message': 'Token is missing'}), 401
        
        try:
            data = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE id = ?", (data['user_id'],))
            current_user = cursor.fetchone()
            conn.close()
            
            if not current_user:
                return jsonify({'message': 'User not found'}), 401
            
        except jwt.ExpiredSignatureError:
            return jsonify({'message': 'Token has expired'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'message': 'Invalid token'}), 401
        
        return f(current_user, *args, **kwargs)
    
    return decorated

@auth_bp.route('/auth/login', methods=['POST'])
def login():
    """User login endpoint"""
    try:
        data = request.get_json()
        username = data.get('username')
        password = data.get('password')
        
        if not username or not password:
            return jsonify({'error': 'Username and password are required'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        
        if not user or not verify_password(user['password'], password):
            conn.close()
            return jsonify({'error': 'Invalid username or password'}), 401
        
        # If user is a doctor, fetch their staff details
        staff_data = None
        if user['role'] == 'doctor' and user['staff_id']:
            cursor.execute("SELECT * FROM staff WHERE id = ?", (user['staff_id'],))
            staff = cursor.fetchone()
            if staff:
                staff_data = {
                    'id': staff['id'],
                    'name': staff['name'],
                    'department': staff['department'],
                    'position': staff['position']
                }
        
        conn.close()
        
        # Generate JWT token
        token_expiry = datetime.datetime.utcnow() + datetime.timedelta(days=1)
        token = jwt.encode({
            'user_id': user['id'],
            'username': user['username'],
            'role': user['role'],
            'staff_id': user['staff_id'],
            'exp': token_expiry
        }, SECRET_KEY, algorithm='HS256')
        
        return jsonify({
            'token': token,
            'user': {
                'id': user['id'],
                'username': user['username'],
                'role': user['role'],
                'staff_id': user['staff_id'],
                'staff_data': staff_data
            },
            'expires': token_expiry.isoformat()
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@auth_bp.route('/auth/create-doctor-account', methods=['POST'])
def create_doctor_account():
    """Create a doctor account when a doctor is added to staff"""
    try:
        data = request.get_json()
        staff_id = data.get('staff_id')
        username = data.get('username')
        password = data.get('password')
        
        if not staff_id or not username or not password:
            return jsonify({'error': 'Staff ID, username, and password are required'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if staff exists and is a doctor
        cursor.execute("SELECT * FROM staff WHERE id = ? AND position = 'doctor'", (staff_id,))
        staff = cursor.fetchone()
        
        if not staff:
            conn.close()
            return jsonify({'error': 'Staff not found or not a doctor'}), 404
        
        # Check if username already exists
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Username already exists'}), 409
        
        # Check if doctor already has an account
        cursor.execute("SELECT * FROM users WHERE staff_id = ?", (staff_id,))
        if cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Doctor already has an account'}), 409
        
        # Create user
        user_id = f"U{str(uuid.uuid4())[:8].upper()}"
        hashed_password = hash_password(password)
        
        cursor.execute('''
            INSERT INTO users (id, username, password, role, staff_id)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, username, hashed_password, 'doctor', staff_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'message': 'Doctor account created successfully',
            'user_id': user_id
        }), 201
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@auth_bp.route('/auth/me', methods=['GET'])
@token_required
def get_current_user(current_user):
    """Get current user information"""
    try:
        user_data = {
            'id': current_user['id'],
            'username': current_user['username'],
            'role': current_user['role'],
            'staff_id': current_user['staff_id']
        }
        
        # If user is a doctor, fetch their staff details
        if current_user['role'] == 'doctor' and current_user['staff_id']:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM staff WHERE id = ?", (current_user['staff_id'],))
            staff = cursor.fetchone()
            conn.close()
            
            if staff:
                user_data['staff_data'] = {
                    'id': staff['id'],
                    'name': staff['name'],
                    'department': staff['department'],
                    'position': staff['position']
                }
        
        return jsonify(user_data)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Initialize admin user
def init_admin_user():
    """Initialize admin user if not exists"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM users WHERE role = 'admin'")
    admin = cursor.fetchone()
    
    if not admin:
        user_id = f"U{str(uuid.uuid4())[:8].upper()}"
        hashed_password = hash_password('admin123')  # Default password
        
        cursor.execute('''
            INSERT INTO users (id, username, password, role)
            VALUES (?, ?, ?, ?)
        ''', (user_id, 'admin', hashed_password, 'admin'))
        
        conn.commit()
        print("Admin user created with username 'admin' and password 'admin123'")
    
    conn.close() 