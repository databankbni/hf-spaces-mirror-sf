from flask import Blueprint, request, jsonify
from database import get_db_connection
from datetime import datetime   
import uuid

patients_bp = Blueprint('patients', __name__)

@patients_bp.route('/patients', methods=['GET'])
def get_patients():
    """Get all patients with optional filtering"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get query parameters for filtering
        search = request.args.get('search', '').lower()
        status_filter = request.args.get('status', '')
        department_filter = request.args.get('department', '')
        
        # Build query with filters
        query = "SELECT * FROM patients WHERE 1=1"
        params = []
        
        if search:
            query += " AND (name LIKE ? OR id LIKE ?)"
            params.extend([f'%{search}%', f'%{search}%'])
        
        if status_filter:
            query += " AND status = ?"
            params.append(status_filter)
        
        if department_filter:
            query += " AND department = ?"
            params.append(department_filter)
        
        query += " ORDER BY created_at DESC"
        
        cursor.execute(query, params)
        patients = cursor.fetchall()
        
        # Convert to list of dictionaries
        patients_list = []
        for patient in patients:
            patients_list.append({
                'id': patient['id'],
                'name': patient['name'],
                'age': patient['age'],
                'gender': patient['gender'],
                'department': patient['department'],
                'status': patient['status'],
                'room': patient['room'],
                'admission_date': patient['admission_date'],
                'phone': patient['phone'],
                'created_at': patient['created_at'],
                'updated_at': patient['updated_at']
            })
        
        conn.close()
        return jsonify(patients_list)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@patients_bp.route('/patients/<patient_id>', methods=['GET'])
def get_patient(patient_id):
    """Get a specific patient by ID"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM patients WHERE id = ?", (patient_id,))
        patient = cursor.fetchone()
        
        conn.close()
        
        if patient:
            return jsonify({
                'id': patient['id'],
                'name': patient['name'],
                'age': patient['age'],
                'gender': patient['gender'],
                'department': patient['department'],
                'status': patient['status'],
                'room': patient['room'],
                'admission_date': patient['admission_date'],
                'phone': patient['phone'],
                'created_at': patient['created_at'],
                'updated_at': patient['updated_at']
            })
        else:
            return jsonify({'error': 'Patient not found'}), 404
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@patients_bp.route('/patients', methods=['POST'])
def create_patient():
    """Create a new patient with room validation"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['name', 'age', 'gender', 'department', 'status', 'admission_date', 'phone']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        status = data['status']
        room_id = data.get('room_id') # New: Expecting room ID from frontend
        
        # Room check for admitted patients
        if status == 'Admitted' and not room_id:
            return jsonify({'error': 'A room must be selected for admitted patients.'}), 400

        # Generate patient ID
        patient_id = f"P{str(uuid.uuid4())[:8].upper()}"
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        room_name = ''
        if status == 'Admitted' and room_id:
            # Check room availability
            cursor.execute("SELECT room_number, capacity, current_occupancy FROM rooms WHERE id = ?", (room_id,))
            room = cursor.fetchone()
            if not room:
                conn.close()
                return jsonify({'error': 'Selected room not found'}), 404
            
            if room['current_occupancy'] >= room['capacity']:
                conn.close()
                return jsonify({'error': f"Room {room['room_number']} is full. Capacity: {room['capacity']}"}), 400
            
            room_name = room['room_number']
            # Update room occupancy
            cursor.execute('''
                UPDATE rooms 
                SET current_occupancy = current_occupancy + 1, 
                    status = CASE WHEN current_occupancy + 1 >= capacity THEN 'Occupied' ELSE 'Available' END,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (room_id,))

        cursor.execute('''
            INSERT INTO patients (id, name, age, gender, department, status, room, admission_date, phone)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            patient_id,
            data['name'],
            data['age'],
            data['gender'],
            data['department'],
            status,
            room_id if room_id else '', # Storing ID for easier tracking
            data['admission_date'],
            data['phone']
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'message': 'Patient created successfully',
            'patient_id': patient_id
        }), 201
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@patients_bp.route('/patients/<patient_id>', methods=['PUT'])
def update_patient(patient_id):
    """Update an existing patient and manage room changes"""
    try:
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if patient exists
        cursor.execute("SELECT status, room FROM patients WHERE id = ?", (patient_id,))
        old_patient = cursor.fetchone()
        if not old_patient:
            conn.close()
            return jsonify({'error': 'Patient not found'}), 404
        
        old_status = old_patient['status']
        old_room_id = old_patient['room'] # Stored as ID now
        new_status = data['status']
        new_room_id = data.get('room_id')

        # Logic for room occupancy changes
        # 1. If patient was Discharged and is now Admitted (Occupy)
        # 2. If patient was Admitted and is now Discharged (Free)
        # 3. If patient changed rooms (Free old, Occupy new)
        
        # Case: Changing room while Admitted
        if new_status == 'Admitted' and old_room_id != new_room_id:
            # Free old room if it existed
            if old_room_id:
                cursor.execute("UPDATE rooms SET current_occupancy = MAX(0, current_occupancy - 1), status = 'Available' WHERE id = ?", (old_room_id,))
            
            # Occupy new room
            if new_room_id:
                cursor.execute("SELECT capacity, current_occupancy FROM rooms WHERE id = ?", (new_room_id,))
                new_room = cursor.fetchone()
                if new_room and new_room['current_occupancy'] < new_room['capacity']:
                    cursor.execute('''
                        UPDATE rooms 
                        SET current_occupancy = current_occupancy + 1, 
                            status = CASE WHEN current_occupancy + 1 >= capacity THEN 'Occupied' ELSE 'Available' END
                        WHERE id = ?
                    ''', (new_room_id,))
                else:
                    conn.close()
                    return jsonify({'error': 'New room is not available or full'}), 400

        # Case: Discharging an Admitted patient
        elif old_status == 'Admitted' and new_status != 'Admitted' and old_room_id:
             cursor.execute("UPDATE rooms SET current_occupancy = MAX(0, current_occupancy - 1), status = 'Available' WHERE id = ?", (old_room_id,))
             new_room_id = '' # Clear the room

        # Update patient
        cursor.execute('''
            UPDATE patients 
            SET name = ?, age = ?, gender = ?, department = ?, status = ?, 
                room = ?, admission_date = ?, phone = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (
            data['name'],
            data['age'],
            data['gender'],
            data['department'],
            new_status,
            new_room_id if new_room_id else '',
            data['admission_date'],
            data['phone'],
            patient_id
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Patient updated successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@patients_bp.route('/patients/<patient_id>', methods=['DELETE'])
def delete_patient(patient_id):
    """Delete a patient"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if patient exists and get room info
        cursor.execute("SELECT status, room FROM patients WHERE id = ?", (patient_id,))
        patient = cursor.fetchone()
        
        if not patient:
            conn.close()
            return jsonify({'error': 'Patient not found'}), 404
            
        # Free room if patient was admitted
        if patient['status'] == 'Admitted' and patient['room']:
             cursor.execute("UPDATE rooms SET current_occupancy = MAX(0, current_occupancy - 1), status = 'Available' WHERE id = ?", (patient['room'],))
        
        # Delete patient
        cursor.execute("DELETE FROM patients WHERE id = ?", (patient_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Patient deleted successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@patients_bp.route('/patients/stats', methods=['GET'])
def get_patient_stats():
    """Get patient statistics"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get counts by status
        cursor.execute('''
            SELECT status, COUNT(*) as count 
            FROM patients 
            GROUP BY status
        ''')
        
        stats = {}
        for row in cursor.fetchall():
            stats[row['status']] = row['count']
        
        # Get total count
        cursor.execute("SELECT COUNT(*) as total FROM patients")
        total = cursor.fetchone()['total']
        
        # Calculate growth
        from database import get_monthly_change
        growth = get_monthly_change('patients')
        
        conn.close()
        
        return jsonify({
            'total': total,
            'by_status': stats,
            'growth': growth
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500 

@patients_bp.route('/patients/by-department/<department>', methods=['GET'])
def get_patients_by_department(department):
    """Get patients by department for appointment scheduling"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get query parameters for additional filtering
        search = request.args.get('search', '').lower()
        status_filter = request.args.get('status', '')
        
        # Build query with department filter
        query = "SELECT * FROM patients WHERE department = ?"
        params = [department]
        
        if search:
            query += " AND (name LIKE ? OR id LIKE ?)"
            params.extend([f'%{search}%', f'%{search}%'])
        
        if status_filter:
            query += " AND status = ?"
            params.append(status_filter)
        
        query += " ORDER BY name"
        
        cursor.execute(query, params)
        patients = cursor.fetchall()
        
        # Convert to list of dictionaries
        patients_list = []
        for patient in patients:
            patients_list.append({
                'id': patient['id'],
                'name': patient['name'],
                'age': patient['age'],
                'gender': patient['gender'],
                'department': patient['department'],
                'status': patient['status'],
                'room': patient['room'],
                'phone': patient['phone'],
                'admission_date': patient['admission_date'],
                'created_at': patient['created_at'],
                'updated_at': patient['updated_at']
            })
        
        conn.close()
        return jsonify(patients_list)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500 