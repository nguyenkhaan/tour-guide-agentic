# Claude Corpus Handoff Completion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete only the corpus work left unfinished in the Claude handoff and make the full corpus pass its source and loader gates.

**Architecture:** Preserve every accepted Claude document. Merge reviewed source records first, then complete the isolated Đà Lạt and Nha Trang gaps, correct mutable POI fields from verified current evidence, and use the existing loader/tests as the acceptance boundary.

**Tech Stack:** YAML, Markdown front matter, Python 3.12, Pydantic corpus loader, unittest.

**Spec:** `docs/superpowers/specs/2026-11-14-claude-corpus-handoff-completion-design.md`

## Global Constraints

- Preserve unrelated working-tree changes and accepted Claude documents.
- Do not add dependencies or change API, schema, workflow, embedding model or Qdrant state.
- Do not include mutable prices, opening hours, business phone numbers or unsupported current claims in corpus prose.
- Every corpus source must exist in inventory and match its URL/license exactly.
- New prose is team-authored and ends with `## Nguồn tham khảo` or `## References`.

## Review Focus

- A new inventory entry must not be approved merely because a corpus file references it.
- POI 005–010 documents must retain the correct Nha Trang namespace and `poi_id` in both languages.
- Topic documents must omit `poi_id` and use unique destination-scoped `doc_id` values.
- Current closure/availability uncertainty must clear stale verified price/hour values rather than replace them with guesses.
- The final corpus count must come from loader output, not file presence.

---

### Task 1: Review and merge handed-off sources

**Files:**
- Modify: `data/sources/inventory.yaml`

**Interfaces:**
- Consumes: `scratchpad/sources-dl-*.yaml`, `scratchpad/sources-nt-e.yaml`, inventory schema.
- Produces: approved source records addressable by every handed-off document.

**Acceptance Criteria:**
- IDs are unique; URL/license/notes match reviewed pages.
- Approved entries include `reviewer: "codex"` and remain honest about non-open source terms.

- [ ] Verify each URL and its factual scope.
- [ ] Append non-duplicate entries and set reviewed status.
- [ ] Run `apps/backend/.venv/bin/python scripts/validate_sources.py`.

### Task 2: Complete the remaining Đà Lạt documents

**Files:**
- Create: `data/destinations/da-lat/corpus/di-lai-giao-thong.vi.md`
- Modify: `data/destinations/da-lat/corpus/doi-tien.vi.md`
- Modify: `data/destinations/da-lat/corpus/phong-tuc-trang-phuc.vi.md`

**Interfaces:**
- Consumes: reviewed inventory sources and the existing corpus schema.
- Produces: three accepted Vietnamese topic documents.

**Acceptance Criteria:**
- The new transport document uses the reviewed Wikivoyage source without mutable fares/timetables.
- The two old one-section documents meet the brief and retain their existing IDs.

- [ ] Research and write the three documents.
- [ ] Preview the three document IDs with `scripts.prepare_corpus`.

### Task 3: Complete Nha Trang POIs 005–010

**Files:**
- Modify: Vietnamese documents for `hon-chong`, `dao-khi-hon-lao`, `hon-mieu`, `hon-mun`, `chua-long-son`, `thap-tram-huong`.
- Create: matching `.en.md` documents for the same six POIs.

**Interfaces:**
- Consumes: existing approved POI sources and source-derived facts.
- Produces: twelve accepted POI documents covering `nha-trang:poi:005` through `010` in Vietnamese and English.

**Acceptance Criteria:**
- Old copied/thin prose is replaced with source-grounded narration in the Claude brief style.
- Both languages use correct `doc_id`, filename suffix and `poi_id`; no stale services or operating claims.

- [ ] Verify source facts for all six POIs.
- [ ] Rewrite the six Vietnamese documents.
- [ ] Create six native English documents.
- [ ] Preview all twelve document IDs.

### Task 4: Add five Nha Trang city topics

**Files:**
- Create: `data/destinations/nha-trang/corpus/lich-su-nha-trang.vi.md`
- Create: `data/destinations/nha-trang/corpus/khi-hau-mua-du-lich.vi.md`
- Create: `data/destinations/nha-trang/corpus/van-hoa-ban-dia.vi.md`
- Create: `data/destinations/nha-trang/corpus/dac-san-am-thuc.vi.md`
- Create: `data/destinations/nha-trang/corpus/di-lai-giao-thong.vi.md`

**Interfaces:**
- Consumes: reviewed open/official sources registered in inventory.
- Produces: five destination-scoped topic documents without `poi_id`.

**Acceptance Criteria:**
- Topics cover stable history, climate, culture, food and transport facts without prices/hours.
- Every file meets the brief's structure, licensing and references requirements.

- [ ] Register and review any missing primary sources.
- [ ] Write the five topic documents.
- [ ] Preview all five document IDs.

### Task 5: Reconcile mutable Đà Lạt POI facts

**Files:**
- Modify if evidence supports it: `data/destinations/da-lat/pois.yaml`

**Interfaces:**
- Consumes: current authoritative/reputable evidence for Dinh I, Dinh II, Cam Ly, Prenn and Làng Cù Lần.
- Produces: truthful POI names/tags and conservative price/hour statuses.

**Acceptance Criteria:**
- Closed/non-public sites do not retain verified opening hours or prices.
- Renaming is represented without losing the stable POI namespace; historical incidents are not misrepresented as active restrictions.

- [ ] Verify the five handed-off real-world changes.
- [ ] Apply the smallest evidence-backed YAML corrections.
- [ ] Run affected registry/corpus tests.

### Task 6: Verify the full handoff

**Files:**
- Modify: this plan's checkboxes with actual evidence.

**Interfaces:**
- Consumes: all prior tasks.
- Produces: a loader-clean corpus and test evidence.

**Acceptance Criteria:**
- Source validation passes.
- Full loader preview contains no `Skipped` lines and each destination has at least 60 accepted documents.
- Focused corpus/retrieval tests and secret scan pass.

- [ ] Run source validation and full loader preview.
- [ ] Run focused backend tests.
- [ ] Run `./scripts/check-secrets.sh`.
- [ ] Record final accepted document/chunk counts and mark proven tasks complete.
