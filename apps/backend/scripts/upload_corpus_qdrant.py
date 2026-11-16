import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, model_validator
from qdrant_client import QdrantClient, models

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.core.qdrant import get_qdrant_client
from src.core.setting import get_settings
from src.services.rag_embedding import EMBEDDING_MODEL, VECTOR_SIZE

PAYLOAD_INDEX_FIELDS = ("destination_id", "poi_id", "lang", "doc_id")
UPSERT_BATCH_SIZE = 128


class EmbeddingRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    schema_version: int = Field(strict=True)
    point_id: str
    embedding_model: str
    vector_size: int = Field(strict=True)
    destination_id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    poi_id: str | None = None
    doc_id: str
    chunk_id: str
    section: str = Field(min_length=1)
    text: str = Field(min_length=1)
    title: str = Field(min_length=1)
    lang: str = Field(pattern=r"^(vi|en)$")
    source_id: str = Field(min_length=1)
    source_url: HttpUrl
    license: str = Field(min_length=1)
    retrieved_at: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    source_start: int = Field(ge=0, strict=True)
    source_end: int = Field(gt=0, strict=True)
    collection_version: str = Field(min_length=1)
    content_origin: Literal["source", "team_authored"] = "source"
    document_license: str | None = None
    license_url: str | None = None
    source_license: str | None = None
    source_license_url: str | None = None
    vector: list[float]

    @model_validator(mode="after")
    def validate_record(self) -> "EmbeddingRecord":
        point_id = UUID(self.point_id)
        prefix = f"{self.destination_id}:"
        if (
            self.schema_version != 1
            or self.embedding_model != EMBEDDING_MODEL
            or self.vector_size != VECTOR_SIZE
            or len(self.vector) != VECTOR_SIZE
            or not self.doc_id.startswith(f"{prefix}doc:")
            or not self.chunk_id.startswith(f"{prefix}chunk:")
            or UUID(self.chunk_id.removeprefix(f"{prefix}chunk:")) != point_id
            or (self.poi_id is not None and not self.poi_id.startswith(f"{prefix}poi:"))
            or self.source_end - self.source_start != len(self.text)
        ):
            raise ValueError("Invalid embedding record")
        return self


@dataclass(frozen=True)
class UploadReport:
    collection_name: str
    collection_version: str
    point_count: int
    destination_counts: dict[str, int]


def load_embedding_records(path: Path) -> list[EmbeddingRecord]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise ValueError("Cannot read embedding input") from error
    if not lines:
        raise ValueError("Embedding input is empty")

    records: list[EmbeddingRecord] = []
    for line in lines:
        try:
            record = EmbeddingRecord.model_validate(json.loads(line))
        except (json.JSONDecodeError, ValidationError, ValueError) as error:
            raise ValueError("Invalid embedding record") from error
        records.append(record)
    point_ids = [record.point_id for record in records]
    if len(point_ids) != len(set(point_ids)):
        raise ValueError("Embedding input contains duplicate point IDs")
    return records


def _collection_exists(client: QdrantClient, collection_name: str) -> bool:
    return bool(client.collection_exists(collection_name))


def _record_payload(record: EmbeddingRecord, collection_version: str) -> dict[str, object]:
    payload = record.model_dump(exclude={"point_id", "embedding_model", "vector_size", "vector"})
    payload["source_url"] = str(record.source_url)
    payload["collection_version"] = collection_version
    return payload


def _verify_counts(client: QdrantClient, collection_name: str, expected: Counter[str]) -> None:
    actual_total = client.count(collection_name, exact=True).count
    if actual_total != sum(expected.values()):
        raise ValueError("Qdrant point count does not match input")
    for destination_id, expected_count in expected.items():
        result = client.count(
            collection_name,
            count_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="destination_id", match=models.MatchValue(value=destination_id)
                    )
                ]
            ),
            exact=True,
        )
        if result.count != expected_count:
            raise ValueError("Qdrant destination point count does not match input")


def upload_collection(
    client: QdrantClient,
    records: list[EmbeddingRecord],
    collection_name: str,
    collection_version: str,
) -> UploadReport:
    if not records:
        raise ValueError("Embedding input is empty")
    if not collection_name.strip() or not collection_version.strip():
        raise ValueError("Collection name and version are required")
    if any(record.collection_version != collection_version for record in records):
        raise ValueError("Embedding input collection version does not match upload version")

    # All input validation happens in load_embedding_records before the caller reaches this write.
    if not _collection_exists(client, collection_name):
        client.create_collection(
            collection_name,
            vectors_config=models.VectorParams(size=VECTOR_SIZE, distance=models.Distance.COSINE),
        )
    for field in PAYLOAD_INDEX_FIELDS:
        client.create_payload_index(
            collection_name,
            field_name=field,
            field_schema=models.PayloadSchemaType.KEYWORD,
        )

    for offset in range(0, len(records), UPSERT_BATCH_SIZE):
        batch = records[offset : offset + UPSERT_BATCH_SIZE]
        client.upsert(
            collection_name,
            points=[
                models.PointStruct(
                    id=record.point_id,
                    vector=record.vector,
                    payload=_record_payload(record, collection_version),
                )
                for record in batch
            ],
            wait=True,
        )

    expected = Counter(record.destination_id for record in records)
    _verify_counts(client, collection_name, expected)
    return UploadReport(
        collection_name=collection_name,
        collection_version=collection_version,
        point_count=sum(expected.values()),
        destination_counts=dict(sorted(expected.items())),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--collection")
    parser.add_argument("--version")
    args = parser.parse_args()
    settings = get_settings()
    collection_name = args.collection or settings.qdrant_collection_name
    collection_version = args.version or settings.qdrant_collection_version
    client = None
    try:
        records = load_embedding_records(args.input)
        client = get_qdrant_client(settings)
        report = upload_collection(client, records, collection_name, collection_version)
    except (OSError, ValueError):
        print("Qdrant upload failed. Check the input and Qdrant configuration.", file=sys.stderr)
        return 1
    finally:
        if client is not None:
            client.close()
    print(
        f"Uploaded {report.point_count} points to {report.collection_name} "
        f"({report.collection_version}): {report.destination_counts}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
