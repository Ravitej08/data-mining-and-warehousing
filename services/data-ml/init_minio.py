import os

from minio import Minio


def ensure_research_bucket() -> None:
    endpoint = os.getenv("MINIO_ENDPOINT", "minio")
    port = os.getenv("MINIO_PORT", "9000")
    use_ssl = os.getenv("MINIO_USE_SSL", "false").lower() == "true"
    bucket = os.getenv("MINIO_BUCKET", "research-raw")

    client = Minio(
        f"{endpoint}:{port}",
        access_key=os.environ["MINIO_ACCESS_KEY"],
        secret_key=os.environ["MINIO_SECRET_KEY"],
        secure=use_ssl,
    )

    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
