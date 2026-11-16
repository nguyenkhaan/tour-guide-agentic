import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock
from uuid import UUID

from qdrant_client import QdrantClient

from scripts.upload_corpus_qdrant import load_embedding_records, upload_collection

COLLECTION = "narration_uc03_v2_test"
VERSION = "v2"


def _record(*, destination_id: str = "da-lat", suffix: str = "1") -> dict[str, object]:
    point_id = UUID(int=int(suffix)).__str__()
    text = f"Dữ liệu {suffix}"
    return {
        "schema_version": 1,
        "point_id": point_id,
        "embedding_model": "gemini-embedding-2",
        "vector_size": 768,
        "destination_id": destination_id,
        "poi_id": f"{destination_id}:poi:001",
        "doc_id": f"{destination_id}:doc:example:vi",
        "chunk_id": f"{destination_id}:chunk:{point_id}",
        "section": "Tổng quan",
        "text": text,
        "title": "Ví dụ",
        "lang": "vi",
        "source_id": f"src:{destination_id}:example",
        "source_url": "https://example.org/source",
        "license": "CC BY 4.0",
        "retrieved_at": "2026-11-14",
        "source_start": 0,
        "source_end": len(text),
        "collection_version": "v2",
        "vector": [0.1] * 768,
    }


class QdrantUploadTests(unittest.TestCase):
    def _write_records(self, path: Path, *records: dict[str, object]) -> None:
        path.write_text(
            "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
            encoding="utf-8",
        )

    def test_rejects_invalid_records_before_remote_write(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.jsonl"
            invalid = _record()
            invalid["vector"] = [0.1]
            self._write_records(path, invalid)

            with self.assertRaises(ValueError):
                load_embedding_records(path)

    def test_accepts_corpus_provenance_metadata(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "corpus.jsonl"
            record = _record()
            record.update(
                {
                    "content_origin": "team_authored",
                    "document_license": "CC BY-SA 4.0",
                    "source_license": "Unverified",
                    "source_license_url": "https://example.org/license",
                    "license_url": "https://example.org/license",
                }
            )
            self._write_records(path, record)

            loaded = load_embedding_records(path)

        self.assertEqual(loaded[0].content_origin, "team_authored")
        self.assertEqual(loaded[0].document_license, "CC BY-SA 4.0")
        self.assertEqual(loaded[0].source_license, "Unverified")
        self.assertEqual(loaded[0].source_license_url, "https://example.org/license")

    def test_upload_creates_indexed_collection_and_is_idempotent(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "corpus.jsonl"
            self._write_records(
                path, _record(suffix="1"), _record(destination_id="nha-trang", suffix="2")
            )
            records = load_embedding_records(path)
            client = QdrantClient(":memory:")
            self.addCleanup(client.close)

            first = upload_collection(client, records, COLLECTION, VERSION)
            second = upload_collection(client, records, COLLECTION, VERSION)

        self.assertEqual(first.point_count, 2)
        self.assertEqual(first.destination_counts, {"da-lat": 1, "nha-trang": 1})
        self.assertEqual(second.point_count, 2)
        self.assertEqual(second.destination_counts, first.destination_counts)

    def test_upload_rejects_count_mismatch(self) -> None:
        client = MagicMock()
        client.collection_exists.return_value = True
        client.count.return_value.count = 0

        with self.assertRaisesRegex(ValueError, "point count"):
            upload_collection(
                client, [load_embedding_records_from_dict(_record())], COLLECTION, VERSION
            )


def load_embedding_records_from_dict(record: dict[str, object]):
    with TemporaryDirectory() as directory:
        path = Path(directory) / "record.jsonl"
        path.write_text(json.dumps(record) + "\n", encoding="utf-8")
        return load_embedding_records(path)[0]
