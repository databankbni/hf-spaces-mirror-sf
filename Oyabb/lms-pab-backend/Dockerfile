# Use a standard Python environment
FROM python:3.11

# Set the working directory in the cloud
WORKDIR /app

# Copy the requirements and install them
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy all your server files
COPY . .

# Hugging Face requires servers to run on port 7860
EXPOSE 7860

# Start the Flask app using Gunicorn
CMD ["gunicorn", "-b", "0.0.0.0:7860", "app:app"]