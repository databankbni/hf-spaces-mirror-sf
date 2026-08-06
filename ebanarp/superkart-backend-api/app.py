# Flask REST API that serves sales revenue predictions from the serialized SuperKart model
from flask import Flask, request, jsonify
import joblib
import pandas as pd

app = Flask(__name__)

MODEL_PATH = "superkart_sales_model.pkl"
model = joblib.load(MODEL_PATH)

# Feature columns expected by the trained pipeline, in the order the model was trained on
FEATURE_COLUMNS = [
    "Product_Weight",
    "Product_Sugar_Content",
    "Product_Allocated_Area",
    "Product_Type",
    "Product_MRP",
    "Store_Size",
    "Store_Location_City_Type",
    "Store_Type",
    "Store_Establishment_Age",
]


@app.route("/", methods=["GET"])
def home():
    """Health-check and usage endpoint."""
    return jsonify({
        "message": "SuperKart Sales Forecasting API is up and running.",
        "usage": "Send a POST request to /predict with a JSON body containing the fields listed below.",
        "required_fields": FEATURE_COLUMNS,
    }), 200


@app.route("/predict", methods=["POST"])
def predict():
    """Accepts a JSON payload with product/store attributes and returns the predicted sales revenue."""
    try:
        payload = request.get_json(force=True)

        missing_fields = [col for col in FEATURE_COLUMNS if col not in payload]
        if missing_fields:
            return jsonify({"error": f"Missing required fields: {missing_fields}"}), 400

        # The preprocessing pipeline is embedded in the model, so raw values are passed through as-is
        input_df = pd.DataFrame([payload], columns=FEATURE_COLUMNS)
        prediction = model.predict(input_df)[0]

        return jsonify({
            "Product_Store_Sales_Total_Prediction": round(float(prediction), 2)
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    # Hugging Face Docker Spaces route external traffic to port 7860 by default
    app.run(host="0.0.0.0", port=7860)
