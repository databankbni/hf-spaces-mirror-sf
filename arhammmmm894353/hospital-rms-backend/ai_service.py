from groq import Groq
import os
from datetime import datetime
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

class AIService:
    def __init__(self, api_key=None):
        self.api_key = api_key or os.getenv('GROQ_API_KEY')
        if not self.api_key:
            raise ValueError("Groq API key is required. Set GROQ_API_KEY environment variable or pass api_key parameter.")

        self.client = Groq(api_key=self.api_key)
        self.model = 'llama-3.3-70b-versatile'

        self.system_context = """
        You are an AI assistant for a hospital resource management system. You help with:

        1. **Patient Management**: Answer questions about patient care, symptoms, treatment plans
        2. **Staff Support**: Help with medical procedures, protocols, best practices
        3. **Resource Management**: Assist with equipment, supplies, inventory questions
        4. **Administrative Tasks**: Help with scheduling, documentation, compliance
        5. **Medical Queries**: Provide evidence-based medical information and guidance

        Always be professional, accurate, and helpful. If you're unsure about medical advice,
        recommend consulting with a healthcare professional. Never provide definitive medical
        diagnoses - only general information and guidance.
        """

    def _call(self, prompt, context=""):
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.system_context},
                    {"role": "user", "content": prompt}
                ]
            )
            return {
                'success': True,
                'response': response.choices[0].message.content,
                'timestamp': datetime.now().isoformat()
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'timestamp': datetime.now().isoformat()
            }

    def chat(self, user_message, context=""):
        return self._call(user_message, context)

    def generate_patient_notes(self, symptoms, patient_info=""):
        prompt = f"""
        Generate professional medical notes for a patient with the following information:

        Symptoms: {symptoms}
        Patient Information: {patient_info}

        Please provide:
        1. A brief assessment
        2. Recommended observations
        3. Suggested next steps
        4. Any relevant medical considerations

        Format the response in a clear, professional manner suitable for medical records.
        """
        return self._call(prompt, "patient_notes_generation")

    def suggest_treatment(self, condition, patient_history=""):
        prompt = f"""
        Based on the following condition and patient history, suggest appropriate treatment options:

        Condition: {condition}
        Patient History: {patient_history}

        Please provide:
        1. General treatment approaches
        2. Important considerations
        3. When to seek immediate medical attention
        4. Follow-up recommendations

        Remember: This is for informational purposes only. Always consult with healthcare professionals.
        """
        return self._call(prompt, "treatment_suggestion")

    def resource_optimization(self, current_usage, issues=""):
        prompt = f"""
        Analyze the following hospital resource usage and suggest optimizations:

        Current Usage: {current_usage}
        Issues/Concerns: {issues}

        Please provide:
        1. Resource allocation recommendations
        2. Efficiency improvements
        3. Cost-saving suggestions
        4. Maintenance scheduling tips
        5. Priority recommendations
        """
        return self._call(prompt, "resource_optimization")

    def medical_query(self, question):
        prompt = f"""
        Answer the following medical question with accurate, evidence-based information:

        Question: {question}

        Please provide:
        1. Clear, accurate information
        2. Important considerations
        3. When to seek professional help
        4. Any relevant warnings or precautions

        Keep the response professional and informative, but not diagnostic.
        """
        return self._call(prompt, "medical_query")

ai_service = None

def initialize_ai_service(api_key=None):
    global ai_service
    try:
        ai_service = AIService(api_key)
        return True
    except Exception as e:
        print(f"Failed to initialize AI service: {e}")
        return False

def get_ai_service():
    return ai_service
