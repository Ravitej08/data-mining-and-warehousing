from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from minio import Minio
import psycopg


ROOT = Path(__file__).resolve().parents[4]
load_dotenv(ROOT / ".env", override=False)

ID_NAMESPACE = uuid.UUID("905a05aa-e579-4d55-8525-c2bd74f33558")


def stable_id(kind: str, value: str) -> uuid.UUID:
    return uuid.uuid5(ID_NAMESPACE, f"{kind}:{value}")


@dataclass(frozen=True)
class Config:
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    minio_endpoint: str
    minio_port: int
    minio_access_key: str
    minio_secret_key: str
    minio_bucket: str
    minio_secure: bool
    openalex_api_key: str | None
    mailto: str | None
    http_timeout: float
    arxiv_delay: float

    def connect_postgres(self) -> psycopg.Connection:
        return psycopg.connect(
            host=self.postgres_host,
            port=self.postgres_port,
            dbname=self.postgres_db,
            user=self.postgres_user,
            password=self.postgres_password,
            connect_timeout=10,
        )

    def minio_client(self) -> Minio:
        return Minio(
            f"{self.minio_endpoint}:{self.minio_port}",
            access_key=self.minio_access_key,
            secret_key=self.minio_secret_key,
            secure=self.minio_secure,
        )


def build_config(db_host: str | None, minio_endpoint: str | None) -> Config:
    endpoint = minio_endpoint or os.getenv("MINIO_ENDPOINT", "localhost")
    if "://" in endpoint:
        endpoint = endpoint.split("://", 1)[1]
    return Config(
        postgres_host=db_host or os.getenv("POSTGRES_HOST", "localhost"),
        postgres_port=int(os.getenv("POSTGRES_PORT", "5434")),
        postgres_db=os.environ["POSTGRES_DB"],
        postgres_user=os.environ["POSTGRES_USER"],
        postgres_password=os.environ["POSTGRES_PASSWORD"],
        minio_endpoint=endpoint,
        minio_port=int(os.getenv("MINIO_PORT", os.getenv("MINIO_API_PORT", "9000"))),
        minio_access_key=os.getenv("MINIO_ACCESS_KEY", os.environ.get("MINIO_ROOT_USER", "")),
        minio_secret_key=os.getenv("MINIO_SECRET_KEY", os.environ.get("MINIO_ROOT_PASSWORD", "")),
        minio_bucket=os.getenv("MINIO_BUCKET", "research-raw"),
        minio_secure=os.getenv("MINIO_USE_SSL", "false").lower() == "true",
        openalex_api_key=os.getenv("OPENALEX_API_KEY") or None,
        mailto=os.getenv("INGESTION_MAILTO") or None,
        http_timeout=float(os.getenv("INGESTION_HTTP_TIMEOUT", "45")),
        arxiv_delay=float(os.getenv("ARXIV_REQUEST_DELAY_SECONDS", "3")),
    )
