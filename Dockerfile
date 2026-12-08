FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

ENV PYTHONUNBUFFERED=1 \
    PORT=8080 \
    DB_PATH=/data/shows.db

RUN mkdir -p /data
EXPOSE 8080

# Default command; PORT/DB_PATH can be overridden by the platform (Cloud Run).
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
