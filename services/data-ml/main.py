from fastapi import FastAPI

from init_minio import ensure_research_bucket

app = FastAPI(title="Chanakya Research Commons Data/ML Service")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.on_event("startup")
def startup() -> None:
    ensure_research_bucket()
