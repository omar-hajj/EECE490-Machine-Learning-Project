# Streamlit operator page. It holds no model: it only calls the API (API_URL)
# and reads logged results from the outputs folder mounted at /app/outputs
# (see docker-compose.yml).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    API_URL=http://api:8000 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY requirements-app.lock.txt ./
RUN pip install -r requirements-app.lock.txt

COPY .streamlit ./.streamlit
# The page imports lebanon_energy.app.theme and lebanon_energy.data.upload
# (standard library only), so the package source goes in too.
COPY src ./src
RUN useradd --create-home appuser
USER appuser

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4)"

CMD ["streamlit", "run", "src/lebanon_energy/app/main.py", "--server.port", "8501", "--server.address", "0.0.0.0"]
