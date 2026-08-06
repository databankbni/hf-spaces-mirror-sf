FROM python:3.11-slim

WORKDIR /app

# Copy all local project files into the container
COPY . /app

# Install dependencies from your updated requirements.txt
RUN pip install --no-cache-dir --upgrade -r requirements.txt

# Expose the default port Hugging Face expects
EXPOSE 7860

# Run the Gradio app
CMD ["python", "app.py"]