FROM python:3.11-slim

WORKDIR /app

# System deps for pdfplumber + psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev libpoppler-cpp-dev curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p data

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 8000
