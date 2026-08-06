import os
import numpy as np
import pandas as pd
import gradio as gr
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestRegressor

# --- 1. Load Data (Must be in the same folder as app.py) ---
DATA_FILE = "New Excel.xlsx"
df = pd.read_excel(DATA_FILE, header=2)
df.columns = df.columns.str.strip()
data = df.select_dtypes(include=[np.number])

X = data.iloc[:, 1:5].values
y = data.iloc[:, -7:].values

# FIX: Set random_state here to ensure the split is identical every time
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=43)

# --- 2. Fit Scalers & Model ONCE (Global Scope) ---
x_scaler = StandardScaler().fit(X_train)
y_scaler = StandardScaler().fit(y_train)

X_train_s = x_scaler.transform(X_train)
y_train_s = y_scaler.transform(y_train)

model = RandomForestRegressor(
    n_estimators=1500,
    criterion='squared_error',
    max_depth=3,
    min_samples_split=2,
    min_samples_leaf=1,
    bootstrap=True,
    n_jobs=-1,
    random_state=42,
    verbose=0,
    warm_start=False
).fit(X_train_s, y_train_s)

# --- 3. Prediction Function ---
def predict_surface_roughness(layer_thickness, wall_thickness, print_speed, infill_density):
    input_data = np.array([[layer_thickness, wall_thickness, print_speed, infill_density]])
    input_s = x_scaler.transform(input_data)
    pred_s = model.predict(input_s)
    pred = y_scaler.inverse_transform(pred_s).flatten()
    
    return (f"Predicted Avg. Ra (µm):  {pred[0]:.3f}\n"
            f"Predicted Avg. Rq (µm):  {pred[1]:.3f}\n"
            f"Predicted Avg. Rz (µm):  {pred[2]:.3f}\n"
            f"Predicted Avg. Rv (µm):  {pred[3]:.3f}\n"
            f"Predicted Avg. Rc (µm):  {pred[4]:.3f}\n"
            f"Predicted Avg. RSm:      {pred[5]:.3f}\n"
            f"Predicted Avg. Rt (µm):  {pred[6]:.3f}")

# --- 4. Interface ---
iface = gr.Interface(
    fn=predict_surface_roughness,
    inputs=[
        gr.Number(label="Layer Thickness (mm)", value=0.1),
        gr.Number(label="Wall Thickness (mm)", value=0.4),
        gr.Number(label="Print Speed (mm/s)", value=40),
        gr.Number(label="Infill Density (%)", value=40)
    ],
    outputs="text",
    title="Surface Roughness Prediction"
)

if __name__ == "__main__":
    iface.launch()