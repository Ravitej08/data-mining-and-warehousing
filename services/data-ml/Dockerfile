FROM python:3.12-slim

WORKDIR /app

COPY services/data-ml/requirements-base.txt ./requirements-base.txt
RUN pip install --no-cache-dir -r requirements-base.txt

COPY services/data-ml/requirements-ml.txt ./requirements-ml.txt
RUN pip install --no-cache-dir \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    -r requirements-ml.txt \
    && python -c "import torch; assert torch.version.cuda is None, f'Expected CPU-only PyTorch, got CUDA {torch.version.cuda}'; assert not torch.cuda.is_available(), 'CUDA must not be available in the data-ML image'" \
    && python -m pip check

COPY services/data-ml/main.py services/data-ml/init_minio.py ./
COPY services/data-ml/search ./search
COPY services/data-ml/scripts/ingestion ./scripts/ingestion
COPY services/data-ml/trends ./trends
COPY services/data-ml/assistant ./assistant
COPY services/data-ml/recommendations ./recommendations
COPY services/data-ml/warehouse ./warehouse

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
