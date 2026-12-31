# The API. Build from the repository root: docker compose build api
FROM python:3.13.18-slim-trixie

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# installed before the code is copied, so a code change doesn't reinstall everything
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY ml/ ml/
COPY api/ api/

# run as an ordinary user, who may write only the downloaded data
RUN useradd --create-home app && mkdir data picks && chown app data
USER app

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --start-interval=1s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=4)"]
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
