# Vietnamese POI Corpus Coverage Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every existing Đà Lạt and Nha Trang POI retrievable from at least one approved, non-empty Vietnamese corpus document.

**Architecture:** Keep the current corpus schema and loader unchanged. Replace invalid front-matter source references with the matching approved open source already used by each POI, add concise Vietnamese source-derived content, and make repository tests enforce 30/30 coverage per destination.

**Tech Stack:** YAML, Markdown front matter, Python 3.12, Pydantic corpus loader, unittest.

**Spec:** `docs/superpowers/specs/2026-11-14-poi-corpus-coverage-design.md`

## Global Constraints

- Do not change API, frontend, workflow, corpus schema, embedding model or vector dimensions.
- Only use sources with `status: approved`, a reviewer and a license accepted by `OPEN_LICENSES`.
- `source_id`, `source_url` and `license` must exactly match `data/sources/inventory.yaml`.
- Do not state current price, opening hours or service availability unless the approved source supports the claim and its date is explicit.
- Preserve the user's unrelated working-tree changes.
- Do not upload to Qdrant or use cloud credentials in this phase.

## Review Focus

- A file with front matter but no body must still be rejected as `Empty document` by an isolated test fixture.
- Every POI must have an accepted `lang: vi` document; general destination documents do not count toward POI coverage.
- A document using another destination's source or POI must remain ineligible.
- Derived Wikivoyage content must retain source attribution and CC BY-SA 4.0 metadata.
- Restaurant and accommodation text must avoid presenting mutable listing information as currently verified facts.

---

### Task 1: Pin complete Vietnamese POI coverage in tests

**Files:**
- Modify: `apps/backend/tests/test_rag_preparation.py`

**Interfaces:**
- Consumes: `load_corpus(DestinationRegistry()) -> CorpusResult` and POIs exposed through `DestinationRegistry.data_path()`.
- Produces: repository-level acceptance test requiring every current POI to occur in at least one accepted Vietnamese document.

**Acceptance Criteria:**
- The coverage test reports the exact uncovered POI IDs before data changes.
- Empty-body rejection is tested with a temporary Markdown fixture instead of relying on `mi-quang-82.vi.md` remaining empty.

- [ ] **Step 1: Replace the repository-empty-file assumption**

Split `test_loads_selected_approved_documents_and_skips_empty_documents` into a selected-approved-documents test and an isolated `_read_document` empty-body test using `TemporaryDirectory`.

- [ ] **Step 2: Add `test_every_current_poi_has_an_approved_vietnamese_document`**

Load the complete corpus, collect `poi_id` from documents whose metadata `lang == "vi"`, load all POI IDs for both destinations and assert that the uncovered set is empty.

- [ ] **Step 3: Run the focused test and confirm the expected failure**

Run: `cd apps/backend && uv run --locked python -m unittest tests.test_rag_preparation.CorpusTests -v`

Expected: the new coverage test fails with the 29 currently uncovered POI IDs; the isolated empty-body test passes.

### Task 2: Complete the 11 missing Đà Lạt POI documents

**Files:**
- Modify: `data/destinations/da-lat/corpus/ana-mandara-villas.vi.md`
- Modify: `data/destinations/da-lat/corpus/banh-uot-long-ga-long.vi.md`
- Modify: `data/destinations/da-lat/corpus/binh-an-village.vi.md`
- Modify: `data/destinations/da-lat/corpus/com-chay-thanh-dam.vi.md`
- Modify: `data/destinations/da-lat/corpus/curry-chaaa.vi.md`
- Modify: `data/destinations/da-lat/corpus/dalat-du-parc.vi.md`
- Modify: `data/destinations/da-lat/corpus/dalat-edensee.vi.md`
- Modify: `data/destinations/da-lat/corpus/dalat-palace-heritage.vi.md`
- Modify: `data/destinations/da-lat/corpus/indiagate.vi.md`
- Modify: `data/destinations/da-lat/corpus/samten-hills-da-lat.vi.md`
- Modify: `data/destinations/da-lat/corpus/vcafe.vi.md`

**Interfaces:**
- Consumes: approved inventory sources `src:da-lat:wikivoyage:eat`, `src:da-lat:wikivoyage:sleep` and `src:da-lat:mapcarta:samten-hills`.
- Produces: 11 accepted Vietnamese `Document` objects linked to POIs 020–030 as applicable.

**Acceptance Criteria:**
- Each file has non-empty, concise Vietnamese narration based only on its mapped open source.
- Restaurant files use the Wikivoyage Eat source; accommodation files use Wikivoyage Sleep; Samten Hills uses its Mapcarta source.
- No file contains unsupported current price, hours, booking availability or promotional claims.

- [ ] **Step 1: Verify source pages and reuse terms with web search**

Record only facts supported by the current source page. Use official pages only for cross-checking; do not copy them when their terms are not open.

- [ ] **Step 2: Correct front matter**

Replace the 11 missing/proprietary `source_id` values and their URLs/licenses with the mapped approved inventory entries; set `retrieved_at: 2026-11-14`.

- [ ] **Step 3: Add Vietnamese content**

Use a short title section and one or two descriptive sections. Preserve attribution through front matter and avoid mutable claims.

- [ ] **Step 4: Preview only the 11 document IDs**

Run `scripts.prepare_corpus --document <doc_id>` for every modified document in one command and expect all documents to produce at least one chunk with no skipped entry.

### Task 3: Complete the 7 missing Nha Trang attraction documents

**Files:**
- Modify: `data/destinations/nha-trang/corpus/bai-bien-tran-phu.vi.md`
- Modify: `data/destinations/nha-trang/corpus/bai-dai.vi.md`
- Modify: `data/destinations/nha-trang/corpus/con-se-tre.vi.md`
- Modify: `data/destinations/nha-trang/corpus/dao-khi-hon-lao.vi.md`
- Modify: `data/destinations/nha-trang/corpus/lang-nghe-truong-son.vi.md`
- Modify: `data/destinations/nha-trang/corpus/nha-tho-nui.vi.md`
- Modify: `data/destinations/nha-trang/corpus/vinwonders-nha-trang.vi.md`

**Interfaces:**
- Consumes: approved `wikivoyage:beaches`, `wikivoyage:further-afield`, `wikivoyage:amusement-parks`, `wiki:con-se-tre`, `wiki:nha-tho-nui` and `mapcarta:lang-nghe-truong-son` sources.
- Produces: seven accepted Vietnamese attraction documents.

**Acceptance Criteria:**
- Front matter exactly matches its approved inventory source.
- Content distinguishes central Nha Trang locations from destinations farther away without inventing travel time.
- No ticket price, schedule or attraction availability is asserted as current.

- [ ] **Step 1: Verify each approved source with web search**

- [ ] **Step 2: Correct source metadata and retrieval date**

- [ ] **Step 3: Add concise Vietnamese attraction content**

- [ ] **Step 4: Preview all seven document IDs and require at least one chunk each**

### Task 4: Complete the 11 missing Nha Trang dining and accommodation documents

**Files:**
- Modify: `data/destinations/nha-trang/corpus/alpaca-coffee.vi.md`
- Modify: `data/destinations/nha-trang/corpus/am-thuc-chay-bo-de-sao.vi.md`
- Modify: `data/destinations/nha-trang/corpus/citadines-bayfront-nha-trang.vi.md`
- Modify: `data/destinations/nha-trang/corpus/huyen-huong-banh-can-37.vi.md`
- Modify: `data/destinations/nha-trang/corpus/khach-san-vien-dong.vi.md`
- Modify: `data/destinations/nha-trang/corpus/lac-canh.vi.md`
- Modify: `data/destinations/nha-trang/corpus/mi-quang-82.vi.md`
- Modify: `data/destinations/nha-trang/corpus/nha-trang-lodge.vi.md`
- Modify: `data/destinations/nha-trang/corpus/novotel-nha-trang.vi.md`
- Modify: `data/destinations/nha-trang/corpus/sailing-club-nha-trang.vi.md`
- Modify: `data/destinations/nha-trang/corpus/sheraton-nha-trang.vi.md`

**Interfaces:**
- Consumes: approved `src:nha-trang:wikivoyage:eat`, `coffee-shops` and `sleep` sources.
- Produces: 11 accepted Vietnamese dining/accommodation documents.

**Acceptance Criteria:**
- Each document is tied to the corresponding POI and approved shared Wikivoyage source.
- Descriptions avoid stale prices, hours, discounts, phone numbers and booking claims.

- [ ] **Step 1: Verify the relevant Wikivoyage listings and reuse terms**

- [ ] **Step 2: Correct front matter and set `retrieved_at: 2026-11-14`**

- [ ] **Step 3: Add concise Vietnamese content**

- [ ] **Step 4: Preview all 11 document IDs and require at least one chunk each**

### Task 5: Validate the completed phase-one dataset

**Files:**
- Modify if evidence changes: `docs/superpowers/specs/2026-11-14-poi-corpus-coverage-design.md`
- Modify: `docs/superpowers/plans/2026-11-14-vietnamese-poi-corpus-coverage.md`

**Interfaces:**
- Consumes: all documents from Tasks 2–4 and the acceptance tests from Task 1.
- Produces: verified 60/60 POI Vietnamese corpus coverage and recorded completion evidence.

**Acceptance Criteria:**
- `validate_sources.py` returns `VALID`.
- Full corpus preview has no skipped files and produces chunks for every document.
- Corpus tests and retrieval isolation tests pass.
- A structural audit reports 30/30 covered POIs for each destination.

- [ ] **Step 1: Run source validation**

Run: `apps/backend/.venv/bin/python scripts/validate_sources.py`

Expected: `VALID`.

- [ ] **Step 2: Run full corpus preview**

Run: `uv run --locked --directory apps/backend python -B -m scripts.prepare_corpus`

Expected: exit 0 and no `Skipped` line.

- [ ] **Step 3: Run focused backend tests**

Run: `cd apps/backend && uv run --locked python -m unittest tests.test_rag_preparation tests.test_agentic_tools tests.test_narration -v`

Expected: all tests pass.

- [ ] **Step 4: Run a structural coverage audit**

Use `load_corpus()` and the destination POI files to assert exactly 30/30 covered POIs for both destinations and no skipped corpus files.

- [ ] **Step 5: Mark completed plan checkboxes and record actual document/chunk counts**

Do not mark a task complete from file presence alone; use the loader and test output as evidence.
