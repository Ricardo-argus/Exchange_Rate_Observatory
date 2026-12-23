# customization of image
FROM apache/airflow:2.7.0

# Copy requirements into the image
COPY requirements.txt .

# Install all libraries at once
RUN pip install --no-cache-dir -r requirements.txt