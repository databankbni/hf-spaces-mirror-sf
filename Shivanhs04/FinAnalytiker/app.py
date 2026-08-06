# app.py
from flask import Flask, request, jsonify
from flask_cors import CORS
from retrieval import get_documents, check_missing_documents
from cleaning import clean_data
import logging

# Import all analysis modules
from ProbailityAnalysis import run_analysis as run_profitability_analysis
from LiquidityAnalysis import run_analysis as run_liquidity_analysis
from SolvencyAnalysis import run_analysis as run_solvency_analysis
from EfficiencyAnalysis import run_analysis as run_efficiency_analysis

# Import the observation blueprint
from observation import observation_bp

app = Flask(__name__)
CORS(app)

# Register the observation blueprint (adds /api/generate-observation route)
app.register_blueprint(observation_bp)

# Map analysis types to their functions
ANALYSIS_ROUTES = {
    "profitability": run_profitability_analysis,
    "liquidity": run_liquidity_analysis,
    "solvency": run_solvency_analysis,
    "efficiency": run_efficiency_analysis,
}

# ========== NEW ROOT ROUTE ==========
@app.route('/')
def home():
    return jsonify({
        "message": "FinAnalytiker API is running",
        "endpoints": [
            "GET /api/check-documents?type={profitability|liquidity|solvency|efficiency}",
            "POST /api/start-analysis (body: {\"type\": \"profitability\"})",
            "POST /api/generate-observation (body: {\"ratios\": {...}})"
        ]
    })
# =====================================

@app.route('/api/check-documents', methods=['GET'])
def check_documents():
    analysis_type = request.args.get('type')
    if not analysis_type or analysis_type not in ANALYSIS_ROUTES:
        return jsonify({"error": "Invalid or missing analysis type"}), 400

    try:
        missing = check_missing_documents(analysis_type)
        if not missing:
            return jsonify({"status": "all files present"}), 202
        else:
            return jsonify({"missing_files": missing}), 404
    except Exception as e:
        logging.exception("Document check failed")
        return jsonify({"error": str(e)}), 500

@app.route('/api/start-analysis', methods=['POST'])
def start_analysis():
    data = request.get_json()
    if not data or 'type' not in data:
        return jsonify({"error": "Missing analysis type"}), 400
    analysis_type = data['type']

    if analysis_type not in ANALYSIS_ROUTES:
        return jsonify({"error": f"Unknown analysis type: {analysis_type}"}), 400

    try:
        # 1. Retrieve necessary documents
        file_paths = get_documents(analysis_type)
        # 2. Clean / extract data with LLM
        cleaned_data = clean_data(file_paths, analysis_type)
        # 3. Run the correct analysis
        report = ANALYSIS_ROUTES[analysis_type](cleaned_data)
        return jsonify({
            "status_code": 111,
            "report": report
        })
    except Exception as e:
        logging.exception("Analysis pipeline failed")
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)