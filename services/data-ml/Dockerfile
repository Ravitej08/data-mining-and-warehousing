FROM python:3.12-slim

WORKDIR /app

COPY services/data-ml/requirements-base.txt ./requirements-base.txt
RUN pip install --no-cache-dir -r requirements-base.txt

COPY services/data-ml/main.py services/data-ml/init_minio.py ./

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
