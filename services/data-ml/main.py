from fastapi import FastAPI

from init_minio import ensure_research_bucket
from search.retrieval import SearchRequest, search_research_items

app = FastAPI(title="Chanakya Research Commons Data/ML Service")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/search")
def research_search(request: SearchRequest) -> dict:
    return search_research_items(request)


@app.on_event("startup")
def startup() -> None:
    ensure_research_bucket()
