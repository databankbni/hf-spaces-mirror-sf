from flask import Blueprint, request, jsonify
from database import get_db_connection
from datetime import datetime
import uuid
import requests

staff_bp = Blueprint('staff', __name__)

@staff_bp.route('/staff', methods=['GET'])
def get_staff():
    """Get all staff with optional filtering"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get query parameters for filtering
        search = request.args.get('search', '').lower()
        status_filter = request.args.get('status', '')
        department_filter = request.args.get('department', '')
        position_filter = request.args.get('position', '')
        
        # Build query with filters
        query = "SELECT * FROM staff WHERE 1=1"
        params = []
        
        if search:
            query += " AND (name LIKE ? OR id LIKE ? OR position LIKE ?)"
            params.extend([f'%{search}%', f'%{search}%', f'%{search}%'])
        
        if status_filter:
            query += " AND status = ?"
            params.append(status_filter)
        
        if department_filter:
            query += " AND department = ?"
            params.append(department_filter)
            
        if position_filter:
            query += " AND position = ?"
            params.append(position_filter)
        
        query += " ORDER BY created_at DESC"
        
        cursor.execute(query, params)
        staff = cursor.fetchall()
        
        # Convert to list of dictionaries
        staff_list = []
        for member in staff:
            staff_data = {
                'id': member['id'],
                'name': member['name'],
                'position': member['position'],
                'department': member['department'],
                'email': member['email'],
                'phone': member['phone'],
                'status': member['status'],
                'hire_date': member['hire_date'],
                'created_at': member['created_at'],
                'updated_at': member['updated_at']
            }
            
            # Check if doctor has an account
            if member['position'] == 'doctor':
                cursor.execute("SELECT * FROM users WHERE staff_id = ?", (member['id'],))
                user = cursor.fetchone()
                staff_data['has_account'] = bool(user)
            
            staff_list.append(staff_data)
        
        conn.close()
        return jsonify(staff_list)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@staff_bp.route('/staff/<staff_id>', methods=['GET'])
def get_staff_member(staff_id):
    """Get a specific staff member by ID"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM staff WHERE id = ?", (staff_id,))
        member = cursor.fetchone()
        
        if not member:
            conn.close()
            return jsonify({'error': 'Staff member not found'}), 404
            
        staff_data = {
            'id': member['id'],
            'name': member['name'],
            'position': member['position'],
            'department': member['department'],
            'email': member['email'],
            'phone': member['phone'],
            'status': member['status'],
            'hire_date': member['hire_date'],
            'created_at': member['created_at'],
            'updated_at': member['updated_at']
        }
        
        # Check if doctor has an account
        if member['position'] == 'doctor':
            cursor.execute("SELECT * FROM users WHERE staff_id = ?", (member['id'],))
            user = cursor.fetchone()
            staff_data['has_account'] = bool(user)
            if user:
                staff_data['username'] = user['username']
        
        conn.close()
        return jsonify(staff_data)
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@staff_bp.route('/staff', methods=['POST'])
def create_staff():
    """Create a new staff member"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['name', 'position', 'department', 'email', 'phone', 'status', 'hire_date']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        # Generate staff ID
        staff_id = f"S{str(uuid.uuid4())[:8].upper()}"
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO staff (id, name, position, department, email, phone, status, hire_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            staff_id,
            data['name'],
            data['position'],
            data['department'],
            data['email'],
            data['phone'],
            data['status'],
            data['hire_date']
        ))
        
        conn.commit()
        
        response_data = {
            'message': 'Staff member created successfully',
            'staff_id': staff_id
        }
        
        # If position is doctor and account credentials are provided, create user account
        if data['position'] == 'doctor' and 'account' in data:
            account_data = data['account']
            
            if 'username' in account_data and 'password' in account_data:
                try:
                    from auth import hash_password
                    hashed_password = hash_password(account_data['password'])
                    # Create doctor account
                    cursor.execute('''
                        INSERT INTO users (id, username, password, role, staff_id)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (
                        f"U{str(uuid.uuid4())[:8].upper()}",
                        account_data['username'],
                        hashed_password,
                        'doctor',
                        staff_id
                    ))
                    
                    conn.commit()
                    response_data['account_created'] = True
                    
                except Exception as account_error:
                    response_data['account_error'] = str(account_error)
        
        conn.close()
        return jsonify(response_data), 201
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@staff_bp.route('/staff/<staff_id>', methods=['PUT'])
def update_staff(staff_id):
    """Update an existing staff member"""
    try:
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if staff member exists
        cursor.execute("SELECT * FROM staff WHERE id = ?", (staff_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Staff member not found'}), 404
        
        # Update staff member
        cursor.execute('''
            UPDATE staff 
            SET name = ?, position = ?, department = ?, email = ?, 
                phone = ?, status = ?, hire_date = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (
            data['name'],
            data['position'],
            data['department'],
            data['email'],
            data['phone'],
            data['status'],
            data['hire_date'],
            staff_id
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Staff member updated successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@staff_bp.route('/staff/<staff_id>/create-account', methods=['POST'])
def create_doctor_account(staff_id):
    """Create a doctor account for an existing doctor staff member"""
    try:
        data = request.get_json()
        
        if 'username' not in data or 'password' not in data:
            return jsonify({'error': 'Username and password are required'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if staff member exists and is a doctor
        cursor.execute("SELECT * FROM staff WHERE id = ? AND position = 'doctor'", (staff_id,))
        staff = cursor.fetchone()
        
        if not staff:
            conn.close()
            return jsonify({'error': 'Staff member not found or not a doctor'}), 404
        
        # Check if doctor already has an account
        cursor.execute("SELECT * FROM users WHERE staff_id = ?", (staff_id,))
        if cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Doctor already has an account'}), 409
        
        # Check if username is already taken
        cursor.execute("SELECT * FROM users WHERE username = ?", (data['username'],))
        if cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Username already exists'}), 409
        
        # Create user account
        from auth import hash_password
        user_id = f"U{str(uuid.uuid4())[:8].upper()}"
        hashed_password = hash_password(data['password'])
        
        cursor.execute('''
            INSERT INTO users (id, username, password, role, staff_id)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            user_id,
            data['username'],
            hashed_password,
            'doctor',
            staff_id
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'message': 'Doctor account created successfully',
            'user_id': user_id
        }), 201
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@staff_bp.route('/staff/<staff_id>', methods=['DELETE'])
def delete_staff(staff_id):
    """Delete a staff member"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if staff member exists
        cursor.execute("SELECT * FROM staff WHERE id = ?", (staff_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Staff member not found'}), 404
        
        # Delete associated user account if exists
        cursor.execute("DELETE FROM users WHERE staff_id = ?", (staff_id,))
        
        # Delete staff member
        cursor.execute("DELETE FROM staff WHERE id = ?", (staff_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Staff member deleted successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@staff_bp.route('/staff/stats', methods=['GET'])
def get_staff_stats():
    """Get staff statistics"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get counts by status
        cursor.execute('''
            SELECT status, COUNT(*) as count 
            FROM staff 
            GROUP BY status
        ''')
        
        stats = {}
        for row in cursor.fetchall():
            stats[row['status']] = row['count']
        
        # Get counts by department
        cursor.execute('''
            SELECT department, COUNT(*) as count 
            FROM staff 
            GROUP BY department
        ''')
        
        dept_stats = {}
        for row in cursor.fetchall():
            dept_stats[row['department']] = row['count']
        
        # Get counts by position
        cursor.execute('''
            SELECT position, COUNT(*) as count 
            FROM staff 
            GROUP BY position
        ''')
        
        position_stats = {}
        for row in cursor.fetchall():
            position_stats[row['position']] = row['count']
        
        # Get total count
        cursor.execute("SELECT COUNT(*) as total FROM staff")
        total = cursor.fetchone()['total']
        
        # Calculate growth
        from database import get_monthly_change
        growth = get_monthly_change('staff')
        
        conn.close()
        
        return jsonify({
            'total': total,
            'by_status': stats,
            'by_department': dept_stats,
            'by_position': position_stats,
            'growth': growth
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@staff_bp.route('/doctors', methods=['GET'])
def get_doctors():
    """Get all doctors"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM staff WHERE position = 'doctor' ORDER BY name")
        doctors = cursor.fetchall()
        
        # Convert to list of dictionaries
        doctors_list = []
        for doctor in doctors:
            doctors_list.append({
                'id': doctor['id'],
                'name': doctor['name'],
                'department': doctor['department'],
                'email': doctor['email'],
                'phone': doctor['phone'],
                'status': doctor['status']
            })
        
        conn.close()
        return jsonify(doctors_list)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500 