import json
import runpy
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import yaml
from langchain_core.documents import Document

from scripts.prepare_corpus import _write_embeddings
from src.services.destination_registry import REPOSITORY_ROOT, DestinationRegistry
from src.services.poi_pricing import quote_ticket_price
from src.services.rag_corpus import MAX_CHUNK_CHARS, _read_document, load_corpus, split_document
from src.services.rag_embedding import (
    BATCH_INTERVAL_SECONDS,
    BATCH_SIZE,
    EMBEDDING_MODEL,
    VECTOR_SIZE,
    EmbeddingError,
    GeminiEmbedder,
)
from src.shared.destination_dto import DestinationPoiSummary
from src.shared.trip_profile_dto import Travelers

SYNTHETIC_CREDENTIAL = "unit-test"
APPROVED_DOCUMENTS = frozenset({"da-lat:doc:ga-da-lat:vi", "nha-trang:doc:chua-long-son:vi"})


def example_document() -> Document:
    return Document(
        id="da-lat:doc:example:vi",
        page_content="# Ví dụ\n\nĐây là phần mở đầu.\n\n## Lịch sử\n\nNội dung lịch sử.\n",
        metadata={"destination_id": "da-lat", "lang": "vi", "title": "Ví dụ"},
    )


class CorpusTests(unittest.TestCase):
    def test_expansion_ticket_tables_keep_conditional_fares_out_of_default_quotes(self):
        rows = {
            row["poi_id"]: DestinationPoiSummary.model_validate(row)
            for row in DestinationRegistry().list_pois("nha-trang")
        }
        museum = rows["nha-trang:poi:072"]
        park = rows["nha-trang:poi:080"]
        for poi, expected in ((museum, 20000), (park, 170000)):
            quote = quote_ticket_price(poi, Travelers(adults=1, children=[]))
            self.assertEqual(quote.status, "verified")
            self.assertEqual(quote.total_vnd, expected)
            for rule in poi.ticket_prices:
                if rule.price_vnd == 0:
                    self.assertIsNone(rule.traveler_group)
        for poi, height in ((museum, 119), (museum, 120), (park, 99), (park, 100), (park, 140)):
            travelers = Travelers(adults=1, children=[8], child_heights_cm=[height])
            quote = quote_ticket_price(poi, travelers)
            self.assertEqual(quote.status, "unverified")
            self.assertIsNone(quote.total_vnd)

    def test_source_inventory_distinguishes_article_query_identifiers(self):
        root = Path(__file__).resolve().parents[3]
        validator = runpy.run_path(str(root / "scripts/validate_sources.py"))["validate_inventory"]
        base = {
            "destination_id": "da-lat",
            "publisher": "Synthetic publisher",
            "license": "Unverified",
            "retrieved_at": "2026-11-20",
            "collector": "synthetic-collector",
            "reviewer": "synthetic-reviewer",
            "status": "approved",
            "data_type": "poi_info",
            "extracted_fields": ["name_vi"],
        }
        sources = [
            {
                **base,
                "source_id": "src:da-lat:example:first",
                "url": "https://example.test/article/?id=first",
            },
            {
                **base,
                "source_id": "src:da-lat:example:second",
                "url": "https://example.test/article/?id=second",
            },
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "inventory.yaml"
            path.write_text(yaml.safe_dump({"sources": sources}), encoding="utf-8")
            self.assertEqual(validator(path), [])
            sources[1]["url"] = "https://example.test/article?id=first"
            path.write_text(yaml.safe_dump({"sources": sources}), encoding="utf-8")
            errors = validator(path)
            self.assertEqual(len(errors), 1)
            self.assertIn("Trùng lặp URL", errors[0])

    def test_loads_selected_approved_documents(self):
        registry = DestinationRegistry()
        result = load_corpus(registry, APPROVED_DOCUMENTS)

        self.assertEqual({document.id for document in result.documents}, APPROVED_DOCUMENTS)
        self.assertTrue(all("source_url" in document.metadata for document in result.documents))

    def test_rejects_empty_document_body(self):
        markdown = """---
destination_id: da-lat
doc_id: da-lat:doc:example:vi
lang: vi
title: Ví dụ
source_id: src:da-lat:example
source_url: https://example.org/travel
license: CC BY 4.0
retrieved_at: 2026-11-14
status: approved
---
"""
        with TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            path = folder / "example.vi.md"
            path.write_text(markdown, encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Empty document"):
                _read_document(path, folder, "da-lat", {}, set())

    def test_every_current_poi_has_an_approved_vietnamese_document(self):
        registry = DestinationRegistry()
        corpus = load_corpus(registry)
        covered = {
            document.metadata["poi_id"]
            for document in corpus.documents
            if document.metadata["lang"] == "vi" and "poi_id" in document.metadata
        }
        expected = set()
        for destination in registry.catalog():
            rows = yaml.safe_load(
                registry.data_path(destination.destination_id, "poi_path").read_bytes()
            )["pois"]
            expected.update(row["poi_id"] for row in rows)

        self.assertEqual(expected - covered, set())

    def test_load_corpus_validates_hotel_poi_ids_across_both_files_and_rejects_unknown(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "data"
            shutil.copytree(REPOSITORY_ROOT / "data", root)
            doc_path = root / "destinations/da-lat/corpus/western-hill-test.vi.md"
            template = """---
doc_id: "da-lat:doc:western-hill-test:vi"
destination_id: "da-lat"
poi_id: "{poi_id}"
lang: "vi"
title: "The Western Hill Dalat Hotel"
source_id: "src:da-lat:wikivoyage:sleep"
source_url: "https://en.wikivoyage.org/wiki/Da_Lat#Sleep"
license: "CC BY-SA 4.0"
content_origin: "team_authored"
document_license: "CC BY-SA 4.0"
retrieved_at: "2026-11-20"
status: "approved"
---
Khách sạn gần trung tâm Đà Lạt.
"""
            doc_path.write_text(template.format(poi_id="da-lat:poi:035"), encoding="utf-8")
            result = load_corpus(
                DestinationRegistry(root),
                frozenset({"da-lat:doc:western-hill-test:vi", "da-lat:doc:ana-mandara-villas:vi"}),
            )
            self.assertEqual(
                {doc.id for doc in result.documents},
                {"da-lat:doc:western-hill-test:vi", "da-lat:doc:ana-mandara-villas:vi"},
            )

            for invalid_poi_id in ("da-lat:poi:999", "nha-trang:poi:035"):
                with self.subTest(poi_id=invalid_poi_id):
                    doc_path.write_text(template.format(poi_id=invalid_poi_id), encoding="utf-8")
                    skipped_result = load_corpus(DestinationRegistry(root))
                    self.assertNotIn(
                        "da-lat:doc:western-hill-test:vi",
                        {doc.id for doc in skipped_result.documents},
                    )
                    self.assertIn("da-lat/western-hill-test.vi.md", skipped_result.skipped)

    def test_team_authored_document_requires_its_own_license(self):
        url = "https://example.org/travel"
        sources = {
            "src:general:example": {
                "destination_id": "general",
                "url": url,
                "license": "Unverified",
                "status": "approved",
                "reviewer": "test-reviewer",
            }
        }
        markdown = f"""---
destination_id: da-lat
doc_id: da-lat:doc:example:vi
lang: vi
title: Ví dụ
source_id: src:general:example
source_url: {url}
license: Unverified
content_origin: team_authored
document_license: {{document_license}}
retrieved_at: 2026-11-11
status: approved
---
Nội dung nhóm biên soạn.
"""
        with TemporaryDirectory() as directory:
            folder = Path(directory).resolve()
            path = folder / "example.vi.md"
            path.write_text(markdown.format(document_license="null"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Missing license for team-authored document"):
                _read_document(path, folder, "da-lat", sources, set())
            path.write_text(markdown.format(document_license="CC BY 4.0"), encoding="utf-8")
            document = _read_document(path, folder, "da-lat", sources, set())
            self.assertEqual(document.metadata["license"], "CC BY 4.0")
            self.assertEqual(document.metadata["source_license"], "Unverified")
            self.assertEqual(document.metadata["source_url"], url)

    def test_splits_sections_and_preserves_exact_spans(self):
        document = example_document()
        document.page_content += "a" * (MAX_CHUNK_CHARS + 10)
        document.page_content += "\n\n## Nguồn tham khảo\n\nNguồn không dùng để embed.\n"
        chunks = split_document(document)

        self.assertEqual(chunks[0].metadata["section"], "Tổng quan")
        self.assertEqual({chunk.metadata["section"] for chunk in chunks[1:]}, {"Lịch sử"})
        self.assertGreater(len(chunks), 2)
        for chunk in chunks:
            left = chunk.metadata["source_start"]
            right = chunk.metadata["source_end"]
            self.assertEqual(chunk.page_content, document.page_content[left:right])
            self.assertLessEqual(len(chunk.page_content), MAX_CHUNK_CHARS)
        self.assertEqual(
            [chunk.id for chunk in chunks], [chunk.id for chunk in split_document(document)]
        )


class EmbeddingTests(unittest.TestCase):
    def test_embeds_search_query_with_paired_task_format(self):
        def respond(request):
            body = json.loads(request.content)
            self.assertEqual(len(body["requests"]), 1)
            item = body["requests"][0]
            self.assertEqual(item["outputDimensionality"], VECTOR_SIZE)
            self.assertEqual(
                item["content"]["parts"], [{"text": "task: search result | query: Ga Đà Lạt"}]
            )
            return httpx.Response(200, json={"embeddings": [{"values": [0.5] * VECTOR_SIZE}]})

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            vector = GeminiEmbedder(client, SYNTHETIC_CREDENTIAL).embed_query("Ga Đà Lạt")
        self.assertEqual(vector, [0.5] * VECTOR_SIZE)

    def test_query_reports_quota_without_waiting_through_long_retry_after(self):
        respond = unittest.mock.Mock(
            return_value=httpx.Response(429, headers={"Retry-After": "60"})
        )
        with (
            httpx.Client(transport=httpx.MockTransport(respond)) as client,
            patch("src.services.rag_embedding.sleep") as pause,
            self.assertRaises(EmbeddingError) as error,
        ):
            GeminiEmbedder(client, SYNTHETIC_CREDENTIAL).embed_query("Ga Đà Lạt")
        self.assertTrue(error.exception.retryable)
        respond.assert_called_once()
        pause.assert_not_called()

    def test_sends_separate_inputs_and_validates_vector_shape(self):
        chunks = split_document(example_document())

        def respond(request):
            self.assertEqual(request.headers["x-goog-api-key"], SYNTHETIC_CREDENTIAL)
            self.assertTrue(request.url.path.endswith("/gemini-embedding-2:batchEmbedContents"))
            requests = json.loads(request.content)["requests"]
            self.assertEqual(len(requests), len(chunks))
            for item, chunk in zip(requests, chunks, strict=True):
                self.assertEqual(item["outputDimensionality"], VECTOR_SIZE)
                self.assertEqual(
                    item["content"]["parts"],
                    [{"text": f"title: Ví dụ | text: {chunk.page_content}"}],
                )
            return httpx.Response(
                200, json={"embeddings": [{"values": [1.0] * VECTOR_SIZE} for _ in requests]}
            )

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            vectors = GeminiEmbedder(client, SYNTHETIC_CREDENTIAL).embed(chunks)
        self.assertEqual(len(vectors), len(chunks))

    def test_retries_quota_once_and_redacts_provider_body(self):
        statuses = iter((429, 429))

        def respond(_request):
            return httpx.Response(
                next(statuses), headers={"Retry-After": "27"}, text=SYNTHETIC_CREDENTIAL
            )

        with (
            httpx.Client(transport=httpx.MockTransport(respond)) as client,
            patch("src.services.rag_embedding.sleep") as pause,
        ):
            with self.assertRaisesRegex(EmbeddingError, r"^Gemini embedding failed \(HTTP 429\)$"):
                GeminiEmbedder(client, SYNTHETIC_CREDENTIAL).embed(
                    split_document(example_document())
                )
        pause.assert_called_once_with(27)

    def test_waits_between_batches(self):
        chunk = split_document(example_document())[0]
        embedder = GeminiEmbedder(httpx.Client(), SYNTHETIC_CREDENTIAL)
        with (
            embedder.client,
            patch.object(embedder, "_embed_batch", side_effect=lambda batch: [[1.0]] * len(batch)),
            patch("src.services.rag_embedding.sleep") as pause,
        ):
            self.assertEqual(len(embedder.embed([chunk] * (BATCH_SIZE + 1))), BATCH_SIZE + 1)
        pause.assert_called_once_with(BATCH_INTERVAL_SECONDS)

    def test_rejects_invalid_vector_dimensions(self):
        def respond(_request):
            return httpx.Response(200, json={"embeddings": [{"values": [1.0]}]})

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            with self.assertRaisesRegex(EmbeddingError, "vector values are invalid"):
                GeminiEmbedder(client, SYNTHETIC_CREDENTIAL).embed(
                    split_document(example_document())[:1]
                )


class EmbeddingExportTests(unittest.TestCase):
    def test_writes_complete_jsonl_and_preserves_existing_export_on_failure(self):
        document = example_document()
        document.metadata.update(
            doc_id=document.id,
            source_url="https://example.org/travel",
            license="CC BY 4.0",
        )
        chunks = split_document(document)
        vectors = [[float(index + 1)] * VECTOR_SIZE for index in range(len(chunks))]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "embeddings.jsonl"
            _write_embeddings(path, chunks, vectors)
            original = path.read_text(encoding="utf-8")
            records = [json.loads(line) for line in original.splitlines()]
            for record, chunk, vector in zip(records, chunks, vectors, strict=True):
                self.assertEqual(record["point_id"], chunk.id)
                self.assertEqual(record["text"], chunk.page_content)
                self.assertEqual(record["vector"], vector)
                self.assertEqual(record["embedding_model"], EMBEDDING_MODEL)
                self.assertEqual(record["vector_size"], VECTOR_SIZE)
                for key, value in chunk.metadata.items():
                    self.assertEqual(record[key], value)

            with self.assertRaises(ValueError):
                _write_embeddings(path, chunks, vectors[:-1])
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertEqual(list(path.parent.iterdir()), [path])
