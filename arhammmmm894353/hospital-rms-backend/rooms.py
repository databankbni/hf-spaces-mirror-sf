from flask import Blueprint, request, jsonify
from database import get_db_connection
from datetime import datetime
import uuid
from auth import token_required

rooms_bp = Blueprint('rooms', __name__)

@rooms_bp.route('/rooms', methods=['GET'])
def get_rooms():
    """Get all rooms with optional filtering"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        department = request.args.get('department', '')
        status = request.args.get('status', '')
        
        query = "SELECT * FROM rooms WHERE 1=1"
        params = []
        
        if department:
            query += " AND department = ?"
            params.append(department)
        
        if status:
            query += " AND status = ?"
            params.append(status)
            
        query += " ORDER BY room_number"
        
        cursor.execute(query, params)
        rooms = cursor.fetchall()
        
        rooms_list = []
        for room in rooms:
            rooms_list.append({
                'id': room['id'],
                'room_number': room['room_number'],
                'type': room['type'],
                'department': room['department'],
                'status': room['status'],
                'capacity': room['capacity'],
                'current_occupancy': room['current_occupancy'],
                'created_at': room['created_at']
            })
            
        conn.close()
        return jsonify(rooms_list)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@rooms_bp.route('/rooms', methods=['POST'])
@token_required
def create_room(current_user):
    """Create a new room (Admin only)"""
    if current_user['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
        
    try:
        data = request.get_json()
        required = ['room_number', 'type', 'department', 'capacity']
        for field in required:
            if field not in data or not data[field]:
                return jsonify({'error': f'Missing required field: {field}'}), 400
                
        room_id = f"R{str(uuid.uuid4())[:8].upper()}"
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if room number already exists
        cursor.execute("SELECT id FROM rooms WHERE room_number = ?", (data['room_number'],))
        if cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Room number already exists'}), 400
            
        cursor.execute('''
            INSERT INTO rooms (id, room_number, type, department, capacity, status)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            room_id,
            data['room_number'],
            data['type'],
            data['department'],
            data['capacity'],
            data.get('status', 'Available')
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Room created successfully', 'id': room_id}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@rooms_bp.route('/rooms/<room_id>', methods=['PUT'])
@token_required
def update_room(current_user, room_id):
    """Update an existing room (Admin only)"""
    if current_user['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
        
    try:
        data = request.get_json()
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if room exists
        cursor.execute("SELECT * FROM rooms WHERE id = ?", (room_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Room not found'}), 404
            
        cursor.execute('''
            UPDATE rooms 
            SET room_number = ?, type = ?, department = ?, capacity = ?, status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (
            data['room_number'],
            data['type'],
            data['department'],
            data['capacity'],
            data['status'],
            room_id
        ))
        
        conn.commit()
        conn.close()
        return jsonify({'message': 'Room updated successfully'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@rooms_bp.route('/rooms/<room_id>', methods=['DELETE'])
@token_required
def delete_room(current_user, room_id):
    """Delete a room (Admin only)"""
    if current_user['role'] != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
        
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if room is occupied
        cursor.execute("SELECT current_occupancy FROM rooms WHERE id = ?", (room_id,))
        room = cursor.fetchone()
        if not room:
            conn.close()
            return jsonify({'error': 'Room not found'}), 404
            
        if room['current_occupancy'] > 0:
            conn.close()
            return jsonify({'error': 'Cannot delete an occupied room'}), 400
            
        cursor.execute("DELETE FROM rooms WHERE id = ?", (room_id,))
        conn.commit()
        conn.close()
        return jsonify({'message': 'Room deleted successfully'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500
