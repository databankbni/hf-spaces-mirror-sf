
# Import necessary libraries
import numpy as np
import joblib  # For loading the serialized model
import pandas as pd  # For data manipulation
from flask import Flask, request, jsonify  # For creating the Flask API

# Initialize Flask app with a name
superkart_api = Flask("superkart_sales_api")

# Load the trained model pipeline
# DOCUMENTATION: 
# In the Hugging Face environment, the joblib 'tuned_gb_model' and 'app.py' 
# will reside in the same root directory. We use a relative path to ensure 
# the app can locate the model regardless of the deployment environment.
model = joblib.load("tuned_gb_model.joblib")

# Define a route for the home page
@superkart_api.get('/')
def home():
    return "Welcome to the SuperKart Sales Forecasting API!"

@superkart_api.post('/v1/predict')
def predict_sales():
    try:
        # Get JSON data from the request
        data = request.get_json()
        print(f"DEBUG: Received payload: {data}") # Log the incoming data

        # We explicitly map the input to our expected feature set
        sample = {
            'Product_Weight': float(data['Product_Weight']),
            'Product_Sugar_Content': data['Product_Sugar_Content'],
            'Product_Allocated_Area': float(data['Product_Allocated_Area']),
            'Product_MRP': float(data['Product_MRP']),
            'Store_Size': data['Store_Size'],
            'Store_Location_City_Type': data['Store_Location_City_Type'],
            'Store_Type': data['Store_Type'],
            'Product_Id_char': data['Product_Id_char'],
            'Store_Age_Years': int(data['Store_Age_Years']),
            'Product_Type_Category': data['Product_Type_Category']
        }

        print(f"DEBUG: Received payload: {sample}") # Log the incoming data

        # Ensure input data matches training features
        # Convert the extracted data into a DataFrame
        input_data = pd.DataFrame([sample])
        
        # Make a prediction using the trained model pipeline
        prediction = model.predict(input_data).tolist()[0]

        # Return the prediction as a JSON response
        return jsonify({'Sales': prediction})
    except Exception as e:
        print(f"CRITICAL ERROR: {str(e)}") # This will appear in your HF logs
        return jsonify({'error': str(e)}), 500

# Run the Flask app
if __name__ == '__main__':
    superkart_api.run(debug=True)
