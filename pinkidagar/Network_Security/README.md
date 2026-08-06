---
title: Network Security
emoji: 🛡️
colorFrom: blue
colorTo: purple
sdk: docker
pinned: false
app_port: 7860
---

# Network Security - Phishing Detection

A machine learning-based network security application for detecting phishing attempts. This application uses advanced ML models to analyze network data and identify potential security threats.

## Features

- 🤖 **ML-Powered Detection**: Uses trained models for accurate phishing detection
- 📊 **Interactive Dashboard**: Beautiful web interface for predictions
- 🔄 **Training Pipeline**: Complete MLOps pipeline with MLflow integration
- 📁 **Batch Processing**: Upload CSV files for bulk predictions
- 🐳 **Docker Support**: Containerized deployment for easy scaling

## Usage

1. **Train Model**: Visit `/train` to start the training pipeline
2. **Make Predictions**: Upload your CSV file at `/predict-ui`
3. **Download Results**: Get prediction results as CSV

## Tech Stack

- FastAPI for the web framework
- Scikit-learn for ML models
- MLflow for experiment tracking
- MongoDB for data storage
- Docker for containerization