from flask import Flask, request, jsonify
import joblib
import pandas as pd
app = Flask(__name__)
model = joblib.load('superkart_sales_model.pkl')
@app.route('/', methods=['GET'])
def home():
    return jsonify({'status':'ok','message':'SuperKart Sales Forecast API'})
@app.route('/predict', methods=['POST'])
def predict():
    try:
        payload = request.get_json(force=True)
        row = pd.DataFrame([payload])
        row['Product_Sugar_Content'] = row['Product_Sugar_Content'].replace({'reg':'Regular'})
        row['Store_Age_Years'] = 2025 - row['Store_Establishment_Year']
        pred = float(model.predict(row)[0])
        return jsonify({'predicted_sales': round(pred, 2)})
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=7860)
