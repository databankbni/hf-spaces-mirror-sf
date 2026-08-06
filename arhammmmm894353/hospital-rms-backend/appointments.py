from flask import Blueprint, request, jsonify
from database import get_db_connection
from datetime import datetime
import uuid
from auth import token_required

appointments_bp = Blueprint('appointments', __name__)

def auto_update_appointment_status():
    """Auto-update appointment status to 'completed' when the appointment time has passed"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get current date and time
        now = datetime.now()
        current_date = now.strftime('%Y-%m-%d')
        current_time = now.strftime('%H:%M')
        
        # Update appointments that have passed to 'completed'
        cursor.execute('''
            UPDATE appointments 
            SET status = 'completed', updated_at = CURRENT_TIMESTAMP
            WHERE (appointment_date < ? OR (appointment_date = ? AND appointment_time < ?))
            AND status = 'scheduled'
        ''', (current_date, current_date, current_time))
        
        updated_count = cursor.rowcount
        conn.commit()
        conn.close()
        
        return updated_count
    except Exception as e:
        print(f"Error in auto_update_appointment_status: {str(e)}")
        return 0

@appointments_bp.route('/appointments', methods=['GET'])
def get_appointments():
    """Get all appointments with optional filtering"""
    try:
        # Auto-update appointment status first
        auto_update_appointment_status()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get query parameters for filtering
        search = request.args.get('search', '').lower()
        status_filter = request.args.get('status', '')
        date_filter = request.args.get('date', '')
        doctor_id = request.args.get('doctor_id', '')
        patient_id = request.args.get('patient_id', '')
        
        # Build query with filters
        query = """
            SELECT 
                a.*, 
                p.name as patient_name, 
                s.name as doctor_name,
                s.department as department
            FROM appointments a
            JOIN patients p ON a.patient_id = p.id
            JOIN staff s ON a.doctor_id = s.id
            WHERE 1=1
        """
        params = []
        
        if search:
            query += " AND (p.name LIKE ? OR s.name LIKE ? OR a.type LIKE ?)"
            params.extend([f'%{search}%', f'%{search}%', f'%{search}%'])
        
        if status_filter:
            query += " AND a.status = ?"
            params.append(status_filter)
        
        if date_filter:
            query += " AND a.appointment_date = ?"
            params.append(date_filter)
        
        if doctor_id:
            query += " AND a.doctor_id = ?"
            params.append(doctor_id)
            
        if patient_id:
            query += " AND a.patient_id = ?"
            params.append(patient_id)
        
        query += " ORDER BY a.appointment_date, a.appointment_time"
        
        cursor.execute(query, params)
        appointments = cursor.fetchall()
        
        # Convert to list of dictionaries
        appointments_list = []
        for appointment in appointments:
            # Check if appointment has medications
            cursor.execute("SELECT COUNT(*) as count FROM medications WHERE appointment_id = ?", 
                          (appointment['id'],))
            med_count = cursor.fetchone()['count']
            
            appointments_list.append({
                'id': appointment['id'],
                'patient_id': appointment['patient_id'],
                'patient_name': appointment['patient_name'],
                'doctor_id': appointment['doctor_id'],
                'doctor_name': appointment['doctor_name'],
                'department': appointment['department'],
                'appointment_date': appointment['appointment_date'],
                'appointment_time': appointment['appointment_time'],
                'type': appointment['type'],
                'status': appointment['status'],
                'notes': appointment['notes'],
                'has_medications': med_count > 0,
                'created_at': appointment['created_at'],
                'updated_at': appointment['updated_at']
            })
        
        conn.close()
        return jsonify(appointments_list)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/appointments/<appointment_id>', methods=['GET'])
def get_appointment(appointment_id):
    """Get a specific appointment by ID"""
    try:
        # Auto-update appointment status first
        auto_update_appointment_status()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        query = """
            SELECT 
                a.*, 
                p.name as patient_name, 
                s.name as doctor_name,
                s.department as department
            FROM appointments a
            JOIN patients p ON a.patient_id = p.id
            JOIN staff s ON a.doctor_id = s.id
            WHERE a.id = ?
        """
        
        cursor.execute(query, (appointment_id,))
        appointment = cursor.fetchone()
        
        if not appointment:
            conn.close()    
            return jsonify({'error': 'Appointment not found'}), 404
        
        # Get medications for this appointment
        cursor.execute("SELECT * FROM medications WHERE appointment_id = ?", (appointment_id,))
        medications = cursor.fetchall()
        
        medications_list = []
        for med in medications:
            medications_list.append({
                'id': med['id'],
                'name': med['name'],
                'dosage': med['dosage'],
                'frequency': med['frequency'],
                'duration': med['duration'],
                'notes': med['notes'],
                'created_at': med['created_at']
            })
        
        appointment_data = {
                'id': appointment['id'],
                'patient_id': appointment['patient_id'],
            'patient_name': appointment['patient_name'],
                'doctor_id': appointment['doctor_id'],
                'doctor_name': appointment['doctor_name'],
            'department': appointment['department'],
                'appointment_date': appointment['appointment_date'],
                'appointment_time': appointment['appointment_time'],
                'type': appointment['type'],
                'status': appointment['status'],
                'notes': appointment['notes'],
            'medications': medications_list,
                'created_at': appointment['created_at'],
                'updated_at': appointment['updated_at']
        }
        
        conn.close()
        return jsonify(appointment_data)
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/appointments', methods=['POST'])
def create_appointment():
    """Create a new appointment"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['patient_id', 'doctor_id', 'appointment_date', 
                          'appointment_time', 'type', 'status']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        # Generate appointment ID
        appointment_id = f"A{str(uuid.uuid4())[:8].upper()}"
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Verify patient and doctor exist
        cursor.execute("SELECT * FROM patients WHERE id = ?", (data['patient_id'],))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Patient not found'}), 404
            
        cursor.execute("SELECT * FROM staff WHERE id = ? AND position = 'doctor'", (data['doctor_id'],))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Doctor not found'}), 404
        
        cursor.execute('''
            INSERT INTO appointments (
                id, patient_id, doctor_id, appointment_date, 
                appointment_time, type, status, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            appointment_id,
            data['patient_id'],
            data['doctor_id'],
            data['appointment_date'],
            data['appointment_time'],
            data['type'],
            data['status'],
            data.get('notes', '')
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'message': 'Appointment created successfully',
            'appointment_id': appointment_id
        }), 201
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/appointments/<appointment_id>', methods=['PUT'])
def update_appointment(appointment_id):
    """Update an existing appointment"""
    try:
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if appointment exists
        cursor.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Appointment not found'}), 404
        
        # Update appointment
        cursor.execute('''
            UPDATE appointments 
            SET patient_id = ?, doctor_id = ?, appointment_date = ?, 
                appointment_time = ?, type = ?, status = ?, notes = ?, 
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (
            data['patient_id'],
            data['doctor_id'],
            data['appointment_date'],
            data['appointment_time'],
            data['type'],
            data['status'],
            data.get('notes', ''),
            appointment_id
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Appointment updated successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/appointments/<appointment_id>/status', methods=['PUT'])
@token_required
def update_appointment_status(current_user, appointment_id):
    """Specifically update ONLY the status of an appointment"""
    try:
        data = request.get_json()
        new_status = data.get('status')
        
        if not new_status:
            return jsonify({'error': 'Status is required'}), 400
            
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if appointment exists
        cursor.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,))
        appointment = cursor.fetchone()
        
        if not appointment:
            conn.close()
            return jsonify({'error': 'Appointment not found'}), 404
            
        # Security: Only the assigned doctor or an admin can update status
        if current_user['role'] == 'doctor' and current_user['staff_id'] != appointment['doctor_id']:
            conn.close()
            return jsonify({'error': 'You can only update your own appointments'}), 403

        # Update status
        cursor.execute('''
            UPDATE appointments 
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (new_status, appointment_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': f'Appointment status updated to {new_status}'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/appointments/<appointment_id>', methods=['DELETE'])
def delete_appointment(appointment_id):
    """Delete an appointment"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if appointment exists
        cursor.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Appointment not found'}), 404
        
        # Delete associated medications
        cursor.execute("DELETE FROM medications WHERE appointment_id = ?", (appointment_id,))
        
        # Delete appointment
        cursor.execute("DELETE FROM appointments WHERE id = ?", (appointment_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Appointment deleted successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/appointments/stats', methods=['GET'])
def get_appointment_stats():
    """Get appointment statistics"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get counts by status
        cursor.execute('''
            SELECT status, COUNT(*) as count 
            FROM appointments 
            GROUP BY status
        ''')
        
        stats = {}
        for row in cursor.fetchall():
            stats[row['status']] = row['count']
        
        # Get counts by type
        cursor.execute('''
            SELECT type, COUNT(*) as count 
            FROM appointments 
            GROUP BY type
        ''')
        
        type_stats = {}
        for row in cursor.fetchall():
            type_stats[row['type']] = row['count']
        
        # Get today's appointments
        today = datetime.now().strftime('%Y-%m-%d')
        cursor.execute('''
            SELECT COUNT(*) as count 
            FROM appointments 
            WHERE appointment_date = ?
        ''', (today,))
        
        today_count = cursor.fetchone()['count']
        
        # Get total count
        cursor.execute("SELECT COUNT(*) as total FROM appointments")
        total = cursor.fetchone()['total']
        
        # Calculate growth
        from database import get_monthly_change
        growth = get_monthly_change('appointments')
        
        conn.close()
        
        return jsonify({
            'total': total,
            'today': today_count,
            'by_status': stats,
            'by_type': type_stats,
            'growth': growth
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/appointments/<appointment_id>/medications', methods=['GET'])
def get_medications(appointment_id):
    """Get medications for a specific appointment"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if appointment exists
        cursor.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Appointment not found'}), 404
        
        # Get medications
        cursor.execute("SELECT * FROM medications WHERE appointment_id = ?", (appointment_id,))
        medications = cursor.fetchall()
        
        medications_list = []
        for med in medications:
            medications_list.append({
                'id': med['id'],
                'name': med['name'],
                'dosage': med['dosage'],
                'frequency': med['frequency'],
                'duration': med['duration'],
                'notes': med['notes'],
                'created_at': med['created_at'],
                'updated_at': med['updated_at']
            })
        
        conn.close()
        return jsonify(medications_list)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/appointments/<appointment_id>/medications', methods=['POST'])
@token_required
def add_medication(current_user, appointment_id):
    """Add a medication to an appointment"""
    try:
        # Check if user is a doctor or admin
        if current_user['role'] not in ['doctor', 'admin']:
            return jsonify({'error': 'Unauthorized'}), 403
            
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['name', 'dosage', 'frequency', 'duration']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if appointment exists
        cursor.execute("SELECT * FROM appointments WHERE id = ?", (appointment_id,))
        appointment = cursor.fetchone()
        
        if not appointment:
            conn.close()
            return jsonify({'error': 'Appointment not found'}), 404
        
        # If user is a doctor, check if they are the doctor for this appointment
        if current_user['role'] == 'doctor' and current_user['staff_id'] != appointment['doctor_id']:
            conn.close()
            return jsonify({'error': 'You can only add medications to your own appointments'}), 403
        
        # Generate medication ID
        medication_id = f"M{str(uuid.uuid4())[:8].upper()}"
        
        cursor.execute('''
            INSERT INTO medications (
                id, appointment_id, name, dosage, frequency, duration, notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            medication_id,
            appointment_id,
            data['name'],
            data['dosage'],
            data['frequency'],
            data['duration'],
            data.get('notes', '')
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'message': 'Medication added successfully',
            'medication_id': medication_id
        }), 201
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/medications/<medication_id>', methods=['PUT'])
@token_required
def update_medication(current_user, medication_id):
    """Update a medication"""
    try:
        # Check if user is a doctor or admin
        if current_user['role'] not in ['doctor', 'admin']:
            return jsonify({'error': 'Unauthorized'}), 403
            
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if medication exists
        cursor.execute("SELECT m.*, a.doctor_id FROM medications m JOIN appointments a ON m.appointment_id = a.id WHERE m.id = ?", (medication_id,))
        medication = cursor.fetchone()
        
        if not medication:
            conn.close()
            return jsonify({'error': 'Medication not found'}), 404
        
        # If user is a doctor, check if they are the doctor for this appointment
        if current_user['role'] == 'doctor' and current_user['staff_id'] != medication['doctor_id']:
            conn.close()
            return jsonify({'error': 'You can only update medications for your own appointments'}), 403
        
        # Update medication
        cursor.execute('''
            UPDATE medications 
            SET name = ?, dosage = ?, frequency = ?, duration = ?, notes = ?, 
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (
            data['name'],
            data['dosage'],
            data['frequency'],
            data['duration'],
            data.get('notes', ''),
            medication_id
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Medication updated successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/medications/<medication_id>', methods=['DELETE'])
@token_required
def delete_medication(current_user, medication_id):
    """Delete a medication"""
    try:
        # Check if user is a doctor or admin
        if current_user['role'] not in ['doctor', 'admin']:
            return jsonify({'error': 'Unauthorized'}), 403
            
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if medication exists
        cursor.execute("SELECT m.*, a.doctor_id FROM medications m JOIN appointments a ON m.appointment_id = a.id WHERE m.id = ?", (medication_id,))
        medication = cursor.fetchone()
        
        if not medication:
            conn.close()
            return jsonify({'error': 'Medication not found'}), 404
        
        # If user is a doctor, check if they are the doctor for this appointment
        if current_user['role'] == 'doctor' and current_user['staff_id'] != medication['doctor_id']:
            conn.close()
            return jsonify({'error': 'You can only delete medications for your own appointments'}), 403
        
        # Delete medication
        cursor.execute("DELETE FROM medications WHERE id = ?", (medication_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Medication deleted successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@appointments_bp.route('/doctor/appointments', methods=['GET'])
@token_required
def get_doctor_appointments(current_user):
    """Get appointments for the logged-in doctor"""
    try:
        # Check if user is a doctor
        if current_user['role'] != 'doctor':
            return jsonify({'error': 'Unauthorized'}), 403
            
        # Auto-update appointment status first
        auto_update_appointment_status()
            
        doctor_id = current_user['staff_id']
        if not doctor_id:
            return jsonify({'error': 'Doctor ID not found'}), 404
            
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get query parameters for filtering
        status_filter = request.args.get('status', '')
        date_filter = request.args.get('date', '')
        
        # Build query with filters
        query = """
            SELECT 
                a.*, 
                p.name as patient_name,
                p.age as patient_age,
                p.gender as patient_gender
            FROM appointments a
            JOIN patients p ON a.patient_id = p.id
            WHERE a.doctor_id = ?
        """
        params = [doctor_id]
        
        if status_filter:
            query += " AND a.status = ?"
            params.append(status_filter)
        
        if date_filter:
            query += " AND a.appointment_date = ?"
            params.append(date_filter)
        
        query += " ORDER BY a.appointment_date, a.appointment_time"
        
        cursor.execute(query, params)
        appointments = cursor.fetchall()
        
        # Convert to list of dictionaries
        appointments_list = []
        for appointment in appointments:
            # Check if appointment has medications
            cursor.execute("SELECT COUNT(*) as count FROM medications WHERE appointment_id = ?", 
                          (appointment['id'],))
            med_count = cursor.fetchone()['count']
            
            appointments_list.append({
                'id': appointment['id'],
                'patient_id': appointment['patient_id'],
                'patient_name': appointment['patient_name'],
                'patient_age': appointment['patient_age'],
                'patient_gender': appointment['patient_gender'],
                'appointment_date': appointment['appointment_date'],
                'appointment_time': appointment['appointment_time'],
                'type': appointment['type'],
                'status': appointment['status'],
                'notes': appointment['notes'],
                'has_medications': med_count > 0,
                'created_at': appointment['created_at'],
                'updated_at': appointment['updated_at']
            })
        
        conn.close()
        return jsonify(appointments_list)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500