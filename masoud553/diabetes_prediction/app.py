import gradio as gr
import pandas as pd
import pickle 


# Load the trained model
with open("diabetes_rf_pipeline.pkl", "rb") as f:
    model = pickle.load(f)

def predict_diabetes(pregnancies, glucose, blood_pressure, skin_thickness,
                     insulin, bmi, diabetes_pedigree, age):

    input_data = pd.DataFrame([{
        "Pregnancies": pregnancies,
        "Glucose": glucose,
        "BloodPressure": blood_pressure,
        "SkinThickness": skin_thickness,
        "Insulin": insulin,
        "BMI": bmi,
        "DiabetesPedigreeFunction": diabetes_pedigree,
        "Age": age
    }])

    prediction = model.predict(input_data)[0]

    return "⚠️ Diabetes Detected" if prediction == 1 else "✅ No Diabetes Detected"

interface = gr.Interface(
    fn=predict_diabetes,
    inputs=[
        gr.Number(label="Pregnancies"),
        gr.Number(label="Glucose"),
        gr.Number(label="Blood Pressure"),
        gr.Number(label="Skin Thickness"),
        gr.Number(label="Insulin"),
        gr.Number(label="BMI"),
        gr.Number(label="Diabetes Pedigree Function"),
        gr.Number(label="Age"),
    ],
    outputs=gr.Text(label="Prediction Result"),
    title="Diabetes Prediction Web App",
    description="Enter patient details to predict diabetes using a trained Random Forest model."
)

interface.launch()
