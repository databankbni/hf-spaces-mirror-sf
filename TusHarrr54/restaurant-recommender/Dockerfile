# Use an official, lightweight Python image
FROM python:3.10-slim

# Create a non-root user with ID 1000 (Required for Hugging Face)
RUN useradd -m -u 1000 user

# Switch to the new user
USER user

# Set up the environment variables and path
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

# Set the working directory
WORKDIR $HOME/app

# Copy requirements and give ownership to the new user
COPY --chown=user requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application files
COPY --chown=user . .

# Expose the Hugging Face required port
EXPOSE 7860

# Start Uvicorn on port 7860
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]