# Lightweight Python base image
FROM python:3.9-slim

# Set the working directory inside the container
WORKDIR /app

# Copy dependency list first to leverage Docker layer caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the Flask app and the serialized model into the container
COPY . .

# Hugging Face Docker Spaces expect the app to listen on port 7860
EXPOSE 7860

# Start the Flask API
CMD ["python", "app.py"]
