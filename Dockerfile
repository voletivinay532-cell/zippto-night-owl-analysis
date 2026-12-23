FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The image ships the committed sample, so the pipeline runs without the 37 MB
# download: `docker run <image> python -m zippto.pipeline --data-dir data/sample`
# For the full dataset, mount it and point --data-dir at the mount.
EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
