FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    HOME=/home/pwuser

WORKDIR /home/pwuser/app

# Install dependencies as root
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Explicitly install Chromium for the root user (it will be shared)
RUN playwright install chromium

# Copy application files
COPY . .

# Set permissions for the user 1000
RUN chown -R 1000:1000 /home/pwuser/app /ms-playwright

# Switch to the non-privileged user
USER 1000

EXPOSE 7860
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
