from flask import Blueprint, request, jsonify
from database import get_db_connection
from datetime import datetime
import uuid

resources_bp = Blueprint('resources', __name__)

@resources_bp.route('/resources', methods=['GET'])
def get_resources():
    """Get all resources with optional filtering"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get query parameters for filtering
        search = request.args.get('search', '').lower()
        status_filter = request.args.get('status', '')
        category_filter = request.args.get('category', '')
        
        # Build query with filters
        query = "SELECT * FROM resources WHERE 1=1"
        params = []
        
        if search:
            query += " AND (name LIKE ? OR id LIKE ? OR location LIKE ?)"
            params.extend([f'%{search}%', f'%{search}%', f'%{search}%'])
        
        if status_filter:
            query += " AND status = ?"
            params.append(status_filter)
        
        if category_filter:
            query += " AND category = ?"
            params.append(category_filter)
        
        query += " ORDER BY created_at DESC"
        
        cursor.execute(query, params)
        resources = cursor.fetchall()
        
        # Convert to list of dictionaries
        resources_list = []
        for resource in resources:
            resources_list.append({
                'id': resource['id'],
                'name': resource['name'],
                'category': resource['category'],
                'status': resource['status'],
                'location': resource['location'],
                'quantity': resource['quantity'],
                'last_maintenance': resource['last_maintenance'],
                'created_at': resource['created_at'],
                'updated_at': resource['updated_at']
            })
        
        conn.close()
        return jsonify(resources_list)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@resources_bp.route('/resources/<resource_id>', methods=['GET'])
def get_resource(resource_id):
    """Get a specific resource by ID"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM resources WHERE id = ?", (resource_id,))
        resource = cursor.fetchone()
        
        conn.close()
        
        if resource:
            return jsonify({
                'id': resource['id'],
                'name': resource['name'],
                'category': resource['category'],
                'status': resource['status'],
                'location': resource['location'],
                'quantity': resource['quantity'],
                'last_maintenance': resource['last_maintenance'],
                'created_at': resource['created_at'],
                'updated_at': resource['updated_at']
            })
        else:
            return jsonify({'error': 'Resource not found'}), 404
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@resources_bp.route('/resources', methods=['POST'])
def create_resource():
    """Create a new resource"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['name', 'category', 'status', 'location', 'quantity']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({'error': f'Missing required field: {field}'}), 400
        
        # Generate resource ID
        resource_id = f"R{str(uuid.uuid4())[:8].upper()}"
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO resources (id, name, category, status, location, quantity, last_maintenance)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            resource_id,
            data['name'],
            data['category'],
            data['status'],
            data['location'],
            data['quantity'],
            data.get('last_maintenance', '')
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'message': 'Resource created successfully',
            'resource_id': resource_id
        }), 201
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@resources_bp.route('/resources/<resource_id>', methods=['PUT'])
def update_resource(resource_id):
    """Update an existing resource"""
    try:
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if resource exists
        cursor.execute("SELECT * FROM resources WHERE id = ?", (resource_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Resource not found'}), 404
        
        # Update resource
        cursor.execute('''
            UPDATE resources 
            SET name = ?, category = ?, status = ?, location = ?, 
                quantity = ?, last_maintenance = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (
            data['name'],
            data['category'],
            data['status'],
            data['location'],
            data['quantity'],
            data.get('last_maintenance', ''),
            resource_id
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Resource updated successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@resources_bp.route('/resources/<resource_id>', methods=['DELETE'])
def delete_resource(resource_id):
    """Delete a resource"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if resource exists
        cursor.execute("SELECT * FROM resources WHERE id = ?", (resource_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Resource not found'}), 404
        
        # Delete resource
        cursor.execute("DELETE FROM resources WHERE id = ?", (resource_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'message': 'Resource deleted successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@resources_bp.route('/resources/stats', methods=['GET'])
def get_resource_stats():
    """Get resource statistics"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get counts by status
        cursor.execute('''
            SELECT status, COUNT(*) as count 
            FROM resources 
            GROUP BY status
        ''')
        
        stats = {}
        for row in cursor.fetchall():
            stats[row['status']] = row['count']
        
        # Get counts by category
        cursor.execute('''
            SELECT category, COUNT(*) as count 
            FROM resources 
            GROUP BY category
        ''')
        
        category_stats = {}
        for row in cursor.fetchall():
            category_stats[row['category']] = row['count']
        
        # Get total count
        cursor.execute("SELECT COUNT(*) as total FROM resources")
        total = cursor.fetchone()['total']
        
        # Get total quantity
        cursor.execute("SELECT SUM(quantity) as total_quantity FROM resources")
        total_quantity = cursor.fetchone()['total_quantity'] or 0
        
        # Calculate growth
        from database import get_monthly_change
        growth = get_monthly_change('resources')
        
        conn.close()
        
        return jsonify({
            'total': total,
            'total_quantity': total_quantity,
            'by_status': stats,
            'by_category': category_stats,
            'growth': growth
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500 