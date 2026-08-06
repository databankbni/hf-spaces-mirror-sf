import gradio as gr
import joblib
import numpy as np

# Load the trained model (this runs once when the Space starts)
model = joblib.load("iris_model.pkl")

species_names = ["setosa", "versicolor", "virginica"]

def predict_flower(sepal_length, sepal_width, petal_length, petal_width):
    # Put the 4 numbers into the shape the model expects
    features = np.array([[sepal_length, sepal_width, petal_length, petal_width]])
    prediction = model.predict(features)[0]
    probabilities = model.predict_proba(features)[0]
    
    result = species_names[prediction]
    confidence = probabilities[prediction]
    
    return f"{result} (confidence: {confidence:.1%})"

# This builds both a web page AND an API automatically
demo = gr.Interface(
    fn=predict_flower,
    inputs=[
        gr.Number(label="Sepal Length (cm)", value=5.1),
        gr.Number(label="Sepal Width (cm)", value=3.5),
        gr.Number(label="Petal Length (cm)", value=1.4),
        gr.Number(label="Petal Width (cm)", value=0.2),
    ],
    outputs=gr.Textbox(label="Predicted Species"),
    title="Iris Flower Classifier",
    description="Enter flower measurements to predict the species"
)

demo.launch()