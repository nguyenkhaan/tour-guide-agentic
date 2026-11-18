import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

import yaml
from langchain_core.documents import Document
from pydantic import BaseModel, Field, HttpUrl, TypeAdapter, ValidationError

from src.services.destination_registry import DestinationRegistry

FRONT_MATTER = re.compile(r"\A---[^\S\n]*\n(.*?)\n---[^\S\n]*(?:\n|\Z)", re.DOTALL)
MARKDOWN_BLOCK = re.compile(
    r"^ {0,3}(?P<fence>`{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}(?P=fence)[`~]*[ \t]*(?:\n|\Z)|\Z)"
    r"|^ {0,3}(?P<level>#{1,6})[ \t]+(?P<heading>[^\n]+)\n?",
    re.MULTILINE | re.DOTALL,
)
REFERENCE_SECTIONS = {
    "chú thích",
    "ghi công",
    "ghi công và nguồn",
    "liên kết ngoài",
    "nguồn",
    "nguồn tham khảo",
    "tham khảo",
    "attribution",
    "external links",
    "references",
    "source",
    "sources",
}
OPEN_LICENSES = {
    "cc by 4.0",
    "cc by-sa 4.0",
    "cc0",
    "cc0 1.0",
    "public domain",
}
MAX_CHUNK_CHARS = 1200
URL = TypeAdapter(HttpUrl)


class CorpusMetadata(BaseModel):
    destination_id: str
    doc_id: str
    poi_id: str | None = None
    lang: str = Field(pattern=r"^(vi|en)$")
    title: str = Field(min_length=1)
    source_id: str
    source_url: str
    license: str
    license_url: str | None = None
    content_origin: Literal["source", "team_authored"] = "source"
    document_license: str | None = None
    retrieved_at: date
    status: str


@dataclass(frozen=True)
class CorpusResult:
    documents: list[Document]
    skipped: dict[str, str]


def _read_document(
    path: Path,
    corpus_path: Path,
    destination_id: str,
    sources: dict[str, dict],
    poi_ids: set[str],
) -> Document:
    if not path.resolve().is_relative_to(corpus_path):
        raise ValueError("File is outside its corpus directory")
    raw = path.read_text(encoding="utf-8-sig")
    front_matter = FRONT_MATTER.match(raw)
    if front_matter is None:
        raise ValueError("Missing Markdown front matter")
    try:
        metadata = CorpusMetadata.model_validate(yaml.safe_load(front_matter[1]))
        URL.validate_python(metadata.source_url)
    except (ValidationError, yaml.YAMLError):
        raise ValueError("Invalid document metadata or source URL") from None
    content = raw[front_matter.end() :]
    if not content.strip():
        raise ValueError("Empty document")
    namespace = rf"{re.escape(destination_id)}:doc:[a-z0-9]+(?:-[a-z0-9]+)*:{metadata.lang}"
    if metadata.destination_id != destination_id or not re.fullmatch(namespace, metadata.doc_id):
        raise ValueError("Document namespace does not match its destination")
    if not path.name.endswith(f".{metadata.lang}.md"):
        raise ValueError("Filename language does not match metadata")
    if metadata.poi_id is not None and metadata.poi_id not in poi_ids:
        raise ValueError("POI does not belong to this destination")
    source = sources.get(metadata.source_id)
    if source is None or source["destination_id"] not in {destination_id, "general"}:
        raise ValueError("Source is missing or belongs to another destination")
    if source.get("url") != metadata.source_url or source.get("license") != metadata.license:
        raise ValueError("URL or license differs from the source inventory")
    if (
        metadata.status != "approved"
        or source.get("status") != "approved"
        or not source.get("reviewer")
    ):
        raise ValueError("Document and source require review")
    effective_license = metadata.license
    if metadata.content_origin == "team_authored":
        if not metadata.document_license:
            raise ValueError("Missing license for team-authored document")
        effective_license = metadata.document_license
    if effective_license.strip().casefold() not in OPEN_LICENSES:
        raise ValueError("No recognized open license")
    document_metadata = metadata.model_dump(mode="json", exclude={"status"}, exclude_none=True)
    if metadata.content_origin == "team_authored":
        document_metadata["source_license"] = metadata.license
        document_metadata["license"] = effective_license
        if metadata.license_url is not None:
            document_metadata["source_license_url"] = document_metadata.pop("license_url")
    return Document(
        id=metadata.doc_id,
        page_content=content,
        metadata=document_metadata,
    )


def load_corpus(
    registry: DestinationRegistry, selected_ids: frozenset[str] = frozenset()
) -> CorpusResult:
    candidates: list[tuple[str, Document]] = []
    skipped: dict[str, str] = {}
    for destination in registry.catalog():
        city = destination.destination_id
        folder = registry.data_path(city, "corpus_path")
        source_rows = yaml.safe_load(registry.data_path(city, "sources_path").read_bytes())[
            "sources"
        ]
        sources = {row["source_id"]: row for row in source_rows}
        if len(sources) != len(source_rows):
            raise ValueError("Duplicate source IDs in inventory")
        poi_rows = yaml.safe_load(registry.data_path(city, "poi_path").read_bytes())["pois"]
        poi_ids = {row["poi_id"] for row in poi_rows if row["destination_id"] == city}
        for path in sorted(folder.rglob("*.md")):
            name = f"{city}/{path.relative_to(folder).as_posix()}"
            try:
                document = _read_document(path, folder, city, sources, poi_ids)
            except (ValueError, OSError) as error:
                skipped[name] = str(error) if isinstance(error, ValueError) else "Cannot read file"
            else:
                candidates.append((name, document))
    counts = Counter(document.id for _, document in candidates)
    documents = []
    for name, document in candidates:
        if counts[document.id] > 1:
            skipped[name] = "Duplicate document ID"
        elif not selected_ids or document.id in selected_ids:
            documents.append(document)
    return CorpusResult(documents, skipped)


def _spans(text: str, start: int, end: int) -> Iterator[tuple[int, int, str]]:
    while start < end:
        stop = min(start + MAX_CHUNK_CHARS, end)
        if stop < end:
            floor = start + MAX_CHUNK_CHARS // 2
            boundary = text.rfind("\n\n", floor, stop)
            if boundary < 0:
                boundary = text.rfind(" ", floor, stop)
            if boundary > start:
                stop = boundary
        fragment = text[start:stop]
        content = fragment.strip()
        if content:
            left = start + len(fragment) - len(fragment.lstrip())
            yield left, left + len(content), content
        start = stop


def split_document(document: Document) -> list[Document]:
    text = document.page_content
    boundaries = [match for match in MARKDOWN_BLOCK.finditer(text) if match["heading"] is not None]
    sections = [("Tổng quan" if document.metadata["lang"] == "vi" else "Overview", 0, len(text))]
    excluded_level = 0
    for index, heading in enumerate(boundaries):
        level = len(heading["level"])
        name = re.sub(r"[ \t]+#+$", "", heading["heading"]).strip()
        end = boundaries[index + 1].start() if index + 1 < len(boundaries) else len(text)
        if index == 0:
            sections[0] = (sections[0][0], 0, heading.start())
        if excluded_level and level > excluded_level:
            continue
        excluded_level = level if name.casefold() in REFERENCE_SECTIONS else 0
        if not excluded_level:
            sections.append((sections[0][0] if level == 1 else name, heading.end(), end))

    chunks = []
    for section, start, end in sections:
        for left, right, content in _spans(text, start, end):
            key = uuid5(NAMESPACE_URL, f"{document.id}:{section}:{left}:{right}:{content}")
            metadata = {
                **document.metadata,
                "chunk_id": f"{document.metadata['destination_id']}:chunk:{key}",
                "section": section,
                "source_start": left,
                "source_end": right,
            }
            chunks.append(Document(id=str(key), page_content=content, metadata=metadata))
    return chunks


def document_sections(document: Document) -> list[tuple[str, str]]:
    """Return approved Markdown content grouped into displayable sections."""

    sections: list[tuple[str, str]] = []
    current_heading: str | None = None
    current_parts: list[str] = []
    for chunk in split_document(document):
        heading = str(chunk.metadata.get("section", "Tổng quan"))
        if current_heading is not None and heading != current_heading:
            sections.append((current_heading, "\n\n".join(current_parts).strip()))
            current_parts = []
        current_heading = heading
        current_parts.append(chunk.page_content)
    if current_heading is not None and current_parts:
        sections.append((current_heading, "\n\n".join(current_parts).strip()))
    return [(heading, content) for heading, content in sections if content]
