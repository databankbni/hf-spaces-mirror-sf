# Import necessary libraries
import numpy as np
import joblib       # For loading the serialized model
import pandas as pd # For data manipulation
from flask import Flask, request, jsonify # For creating the Flask API

# Initialize Flask app with a name
superkart_api = Flask("superkart_api")

# Load the trained churn prediction model
model = joblib.load("xgb_tuned.joblib")

# Define a route for the home page
@superkart_api.get('/')
def home():
    return "SuperKart Sales Prediction API is running!"

# Define an endpoint to predict churn for a single customer
@superkart_api.post('/v1/predict')
def predict_sales():
    # Get JSON data from the request
    data = request.get_json()

    # Extract relevant customer features from the input data. The order of the column names matters.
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

    # 2. Force Explicit Data Types to prevent OneHotEncoder / isnan crashes
    categorical_cols = [
        'Product_Sugar_Content', 'Store_Size', 'Store_Location_City_Type',
        'Store_Type', 'Product_Id_char', 'Product_Type_Category'
    ]
    numeric_cols = [
        'Product_Weight', 'Product_Allocated_Area', 'Product_MRP', 'Store_Age_Years'
    ]

    # Apply string types to categories
    for col in categorical_cols:
        input_data[col] = input_data[col].astype(str)

    # Apply numeric conversions safely
    for col in numeric_cols:
        input_data[col] = pd.to_numeric(input_data[col], errors='coerce')

    # 3. Align Column Order (Matches training feature position criteria)
    feature_order = [
        'Product_Weight', 'Product_Sugar_Content', 'Product_Allocated_Area',
        'Product_MRP', 'Store_Size', 'Store_Location_City_Type',
        'Store_Type', 'Product_Id_char', 'Store_Age_Years', 'Product_Type_Category'
    ]
    input_data = input_data[feature_order]

    # Make a churn prediction using the trained model
    prediction = model.predict(input_data).tolist()[0]

    # Return the prediction as a JSON response
    return jsonify({'Sales': prediction})

# Run the Flask app in debug mode
if __name__ == '__main__':
    superkart_api.run(debug=True)
