
# Import necessary libraries
import numpy as np
import joblib  # For loading the serialized model
import pandas as pd  # For data manipulation
from flask import Flask, request, jsonify  # For creating the Flask API
from pathlib import Path  # For working with file paths -- new code

# Initialize Flask app with a name
superkart_api = Flask("SuperKartAPI")

# Define model path relative to the base directory
BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "gb_tuned_model.joblib"

print("Looking for model at:", MODEL_PATH)
print("Model exists:", MODEL_PATH.exists())

# Load the trained sales prediction model
model = joblib.load(MODEL_PATH)


# Define a route for the home page
@superkart_api.get('/')
def home():
    return "Welcome to the SuperKart Sales Prediction API!"

# Define an endpoint to predict sales for a single product/store combination
@superkart_api.post('/v1/predict')
def predict_sales():
    try:
        # Get JSON data from the request
        data = request.get_json()
        print("Received data:", data)

        # Extract relevant features from the input data. The order of the column names matters.
        sample = {
            'Product_Weight': data['Product_Weight'],
            'Product_Sugar_Content': data['Product_Sugar_Content'],
            'Product_Allocated_Area': data['Product_Allocated_Area'],
            'Product_MRP': data['Product_MRP'],
            'Store_Size': data['Store_Size'],
            'Store_Location_City_Type': data['Store_Location_City_Type'],
            'Store_Type': data['Store_Type'],
            'Product_Id_char': data['Product_Id_char'],
            'Store_Age_Years': data['Store_Age_Years'],
            'Product_Type_Category': data['Product_Type_Category']
        }


        # Convert the extracted data into a DataFrame
        input_data = pd.DataFrame([sample])

        # Make a prediction using the trained model
        prediction = model.predict(input_data)[0]

        # Return the prediction as a JSON response
        return jsonify({'Sales': float(prediction)})

    except Exception as e:
        print("Backend error:", str(e))
        return jsonify({"error": str(e)}), 500

# Run the Flask app in debug mode
if __name__ == '__main__':
    superkart_api.run(debug=True)
