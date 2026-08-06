
# Use a slim Python base image to keep the container lightweight
FROM python:3.9-slim

# Set the working directory inside the container
WORKDIR /app

# Copy all files from the current local directory to the container's working directory
COPY . .

# Install dependencies from the requirements file without using cache to reduce image size
RUN pip install --no-cache-dir --upgrade -r requirements.txt

# Define the command to start the application using Gunicorn
# -w 4: Uses 4 worker processes
# -b 0.0.0.0:7860: Binds the server to port 7860
# app:superkart_api: Points to your Flask instance in app.py
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:7860", "app:superkart_api"]
