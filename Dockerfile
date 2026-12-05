FROM python:3.12.7-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/src PYTHONHASHSEED=0
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Default: end-to-end demo on the sample data (2,000 bonds). Tests: docker run --rm IMAGE python -m pytest -q
CMD ["python", "-m", "bondengine", "demo"]
