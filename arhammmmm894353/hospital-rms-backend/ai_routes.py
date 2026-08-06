from flask import Blueprint, request, jsonify
from ai_service import get_ai_service, initialize_ai_service
from auth import token_required
from database import get_db_connection
import uuid
import os

ai_bp = Blueprint('ai', __name__)

@ai_bp.route('/ai/chat', methods=['POST'])
def ai_chat():
    """General AI chat endpoint"""
    try:
        data = request.get_json()
        user_message = data.get('message', '')
        context = data.get('context', '')
        
        if not user_message:
            return jsonify({'error': 'Message is required'}), 400
        
        ai_service = get_ai_service()
        if not ai_service:
            return jsonify({'error': 'AI service not initialized'}), 500
        
        result = ai_service.chat(user_message, context)
        
        if result['success']:
            return jsonify(result)
        else:
            return jsonify({'error': result['error']}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@ai_bp.route('/ai/patient-notes', methods=['POST'])
def generate_patient_notes():
    """Generate patient notes from symptoms"""
    try:
        data = request.get_json()
        symptoms = data.get('symptoms', '')
        patient_info = data.get('patient_info', '')
        
        if not symptoms:
            return jsonify({'error': 'Symptoms are required'}), 400
        
        ai_service = get_ai_service()
        if not ai_service:
            return jsonify({'error': 'AI service not initialized'}), 500
        
        result = ai_service.generate_patient_notes(symptoms, patient_info)
        
        if result['success']:
            return jsonify(result)
        else:
            return jsonify({'error': result['error']}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@ai_bp.route('/ai/treatment-suggestion', methods=['POST'])
def suggest_treatment():
    """Suggest treatment options"""
    try:
        data = request.get_json()
        condition = data.get('condition', '')
        patient_history = data.get('patient_history', '')
        
        if not condition:
            return jsonify({'error': 'Condition is required'}), 400
        
        ai_service = get_ai_service()
        if not ai_service:
            return jsonify({'error': 'AI service not initialized'}), 500
        
        result = ai_service.suggest_treatment(condition, patient_history)
        
        if result['success']:
            return jsonify(result)
        else:
            return jsonify({'error': result['error']}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@ai_bp.route('/ai/resource-optimization', methods=['POST'])
def optimize_resources():
    """Suggest resource optimization strategies"""
    try:
        data = request.get_json()
        current_usage = data.get('current_usage', '')
        issues = data.get('issues', '')
        
        if not current_usage:
            return jsonify({'error': 'Current usage information is required'}), 400
        
        ai_service = get_ai_service()
        if not ai_service:
            return jsonify({'error': 'AI service not initialized'}), 500
        
        result = ai_service.resource_optimization(current_usage, issues)
        
        if result['success']:
            return jsonify(result)
        else:
            return jsonify({'error': result['error']}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@ai_bp.route('/ai/medical-query', methods=['POST'])
def medical_query():
    """Answer medical questions"""
    try:
        data = request.get_json()
        question = data.get('question', '')
        
        if not question:
            return jsonify({'error': 'Question is required'}), 400
        
        ai_service = get_ai_service()
        if not ai_service:
            return jsonify({'error': 'AI service not initialized'}), 500
        
        result = ai_service.medical_query(question)
        
        if result['success']:
            return jsonify(result)
        else:
            return jsonify({'error': result['error']}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@ai_bp.route('/ai/chat/history', methods=['GET'])
@token_required
def get_chat_history(current_user):
    """Load chat history for the logged-in user"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, role, message, created_at
            FROM chat_history
            WHERE user_id = ?
            ORDER BY created_at ASC
        ''', (current_user['id'],))
        rows = cursor.fetchall()
        conn.close()

        history = []
        for row in rows:
            history.append({
                'id': row['id'],
                'role': row['role'],
                'message': row['message'],
                'timestamp': row['created_at']
            })

        return jsonify(history)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@ai_bp.route('/ai/chat/history', methods=['POST'])
@token_required
def save_chat_message(current_user):
    """Save a single chat message for the logged-in user"""
    try:
        data = request.get_json()
        role = data.get('role')
        message = data.get('message')

        if not role or not message:
            return jsonify({'error': 'Role and message are required'}), 400

        msg_id = f"CH{str(uuid.uuid4())[:8].upper()}"

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO chat_history (id, user_id, role, message)
            VALUES (?, ?, ?, ?)
        ''', (msg_id, current_user['id'], role, message))
        conn.commit()
        conn.close()

        return jsonify({'message': 'Chat message saved', 'id': msg_id}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@ai_bp.route('/ai/chat/history', methods=['DELETE'])
@token_required
def clear_chat_history(current_user):
    """Clear all chat history for the logged-in user"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM chat_history WHERE user_id = ?", (current_user['id'],))
        conn.commit()
        conn.close()

        return jsonify({'message': 'Chat history cleared'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@ai_bp.route('/ai/status', methods=['GET'])
def ai_status():
    """Check AI service status"""
    try:
        ai_service = get_ai_service()
        if ai_service:
            return jsonify({
                'status': 'active',
                'message': 'AI service is running'
            })
        else:
            return jsonify({
                'status': 'inactive',
                'message': 'AI service not initialized'
            })
    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': str(e)
        }), 500 