# observation.py
import os
import logging
from flask import Blueprint, request, jsonify
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

observation_bp = Blueprint('observation', __name__)

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise ValueError("Missing GROQ_API_KEY environment variable.")

groq_client = Groq(api_key=GROQ_API_KEY)

STATUS_ANALYSIS = {
    111: "Profitability Analysis",
    222: "Liquidity Analysis",
    333: "Solvency Analysis",
    444: "Efficiency Analysis",
}

def generate_observation(chart_data: dict, status_code: int) -> str:
    analysis_type = STATUS_ANALYSIS.get(status_code, "Financial Analysis")
    prompt = f"""
You are a senior financial analyst. The following chart data is from a {analysis_type} (status code: {status_code}).
Write a concise, insightful observation of under 250 words that explains the key takeaways, trends, and implications derived from these numbers.

Chart data:
{chart_data}

Do not simply repeat the data. Provide interpretation, context, and what it reveals about the company's financial health. Focus only on the insights visible in the chart data.
"""
    try:
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            temperature=0.2,
            messages=[{"role": "user", "content": prompt}]
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logging.error(f"Groq error: {e}")
        return "Observation could not be generated at this time."

@observation_bp.route('/api/generate-observation', methods=['POST'])
def generate_observation_endpoint():
    data = request.get_json()
    if not data:
        return jsonify({"error": "Invalid JSON"}), 400

    # accept either 'chart_data' or 'ratios' as the data payload
    chart_data = data.get('chart_data') or data.get('ratios')
    status_code = data.get('status_code')

    if not status_code or not chart_data:
        return jsonify({"error": "Missing status_code or chart_data/ratios"}), 400

    if status_code not in STATUS_ANALYSIS:
        return jsonify({"error": f"Invalid status_code: {status_code}"}), 400

    try:
        observation = generate_observation(chart_data, status_code)
        return jsonify({"observation": observation}), 200
    except Exception as e:
        logging.exception("Observation generation failed")
        return jsonify({"error": str(e)}), 500