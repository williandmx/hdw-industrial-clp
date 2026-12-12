# Base Dockerfile — adapt the base image and command to your stack.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY . .

RUN if [ -f requirements.txt ]; then pip install --no-cache-dir -r requirements.txt; fi \
    && useradd --create-home --uid 1000 app

USER app

EXPOSE 8000

# Replace with your application's entrypoint.
CMD ["python", "-m", "src"]
