# Import necessary libraries
import numpy as np
import joblib
import pandas as pd
from flask import Flask, request, jsonify

# Initialize the Flask application
superkart_api = Flask('SuperKart Sales Predictor')

# Load the trained machine learning pipeline
model = joblib.load('superkart_sales_model_v1_0.joblib')


@superkart_api.get('/')
def home():
    return 'Welcome to the SuperKart Sales Prediction API!'


@superkart_api.post('/v1/sales')
def predict_sales():
    # Get the JSON data from the request body
    data = request.get_json()

    # Extract relevant features from the JSON data
    sample = {
        'Product_Weight'           : data['Product_Weight'],
        'Product_Allocated_Area'   : data['Product_Allocated_Area'],
        'Product_MRP'              : data['Product_MRP'],
        'Store_Establishment_Year' : data['Store_Establishment_Year'],
        'Product_Sugar_Content'    : data['Product_Sugar_Content'],
        'Product_Type'             : data['Product_Type'],
        'Store_Size'               : data['Store_Size'],
        'Store_Location_City_Type' : data['Store_Location_City_Type'],
        'Store_Type'               : data['Store_Type'],
    }

    # Convert the extracted data into a Pandas DataFrame
    input_data = pd.DataFrame([sample])

    # Make prediction
    predicted_sales = model.predict(input_data)[0]

    # Convert predicted_sales to Python float
    predicted_sales = round(float(predicted_sales), 2)

    # Return the prediction
    return jsonify({'Predicted Sales Total': predicted_sales})


@superkart_api.post('/v1/salesbatch')
def predict_sales_batch():
    # Get the uploaded CSV file from the request
    file = request.files['file']

    # Read the CSV file into a Pandas DataFrame
    input_data = pd.read_csv(file)

    # Make predictions for all rows in the DataFrame
    predicted_sales = model.predict(input_data).tolist()

    # Create a dictionary of predictions with row index as keys
    output_dict = {str(i): round(float(p), 2) for i, p in enumerate(predicted_sales)}

    # Return the predictions dictionary as a JSON response
    return output_dict


# Run the Flask application in debug mode if this script is executed directly
if __name__ == '__main__':
    superkart_api.run(debug=True)
