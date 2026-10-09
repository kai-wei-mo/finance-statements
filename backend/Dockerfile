FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/ /app/backend/
COPY examples/ /app/examples/

WORKDIR /app/backend

ENV FINANCES_STATEMENTS_DIR=/app/statements \
    FINANCES_CONFIG_DIR=/app/config \
    FINANCES_OUTPUT_DIR=/app/output \
    PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "explorer.api:app", "--host", "0.0.0.0", "--port", "8000"]
