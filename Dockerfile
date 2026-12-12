FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 1000 app
COPY src/ src/
COPY profiles/ profiles/
USER app
ENTRYPOINT ["python", "-m", "src"]
CMD ["/home/app/observations"]
