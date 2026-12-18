FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY api/ api/
COPY pipeline/ pipeline/
COPY analysis/ analysis/
COPY dashboard/ dashboard/
COPY viz/ viz/
COPY .streamlit/ .streamlit/
COPY run_all.py .

EXPOSE 8000 8501

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
