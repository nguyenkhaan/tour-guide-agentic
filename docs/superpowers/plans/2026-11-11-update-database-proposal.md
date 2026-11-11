# Database Proposal Documentation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the raw 32-table draft in `docs/DATABASE.txt` with the user-approved 18-table application schema proposal, including the four persistence tables already implemented in backend code.

**Architecture:** The document will describe self-managed FastAPI authentication on ordinary Supabase Postgres, application conversations, trip state, memory, approvals, trace/audit data, reviews, summaries, operator proposals, and non-secret system configuration. It will consolidate overlapping tables while preserving `trip_states`, `memory_items`, `approval_records`, and `trace_events`; it remains a proposal and does not change migrations or the locked D-15 decision in this task.

**Tech Stack:** PostgreSQL 15+, Supabase Postgres, FastAPI, SQLAlchemy async, JWT.

**Spec:** User-approved 18-table schema in the 2026-11-11 conversation, constrained by `docs/requirement.md`, `docs/product/decisions.md`, and `docs/design/database.md`.

## Global Constraints

- Modify only `docs/DATABASE.txt`; do not change code, migrations, providers, retention values, or permissions.
- Supabase is used only as managed PostgreSQL; authentication is owned by FastAPI and application tables.
- Never document plaintext password storage; use `password_hash` and hashed refresh tokens.
- Preserve the columns and responsibilities of the four backend tables already represented by SQLAlchemy models.
- Mark the 18-table schema as a proposal pending source-of-truth synchronization and migration approval.
- Keep POI/destination source data in versioned files and narration corpus/vector data in Qdrant.

## Review Focus

- `user_id` types must remain compatible with JWT `sub` and the current four backend models.
- No table may duplicate itinerary, memory, or execution trace as a second source of truth.
- Approval records must remain bound to owner, trip, destination, action, target, displayed price, and expiry.
- Logs and audit records must not retain secrets, raw tokens, precise user coordinates, or sensitive health data.
- `system_configs` must explicitly exclude secrets and locked product/security policy.

---

### Task 1: Replace the raw database draft with the approved 18-table proposal

**Files:**
- Modify: `docs/DATABASE.txt`

**Interfaces:**
- Consumes: The approved table groups and consolidation mapping from the conversation; current four-table columns from `apps/backend/migrations/0001_init.sql`.
- Produces: A single readable database proposal containing exactly 18 named application tables, their columns, constraints, relationships, indexes, retention notes, and old-table consolidation mapping.

**Acceptance Criteria:**
- `docs/DATABASE.txt` declares exactly these 18 tables: `users`, `user_sessions`, `user_profiles`, `agent_sessions`, `messages`, `media_files`, `trip_states`, `memory_items`, `approval_records`, `trace_events`, `trip_alerts`, `trip_summaries`, `place_reviews`, `review_reports`, `review_moderation_logs`, `operator_proposals`, `audit_access_logs`, and `system_configs`.
- The four implemented tables retain their current columns, types, checks, indexes, and retention behavior unless an addition is clearly marked as proposed hardening.
- The document explains which original tables were consolidated and why.
- The document states that no migration or code change is performed by this documentation task.

- [ ] **Step 1: Rewrite `docs/DATABASE.txt` as the 18-table PostgreSQL proposal**

Use concise SQL-like table declarations grouped by authentication, conversations, trip workflow, community features, and operations. Include relationship rules, required checks, indexes, retention, redaction, and RLS/access notes.

- [ ] **Step 2: Verify the table inventory**

Run: `rg -n '^table ' docs/DATABASE.txt`

Expected: exactly 18 declarations matching the approved list, with no old duplicate table declarations.

- [ ] **Step 3: Verify the four implemented tables and security invariants are present**

Run: `rg -n '^(table (trip_states|memory_items|approval_records|trace_events)|.*password_hash|.*refresh_token_hash|.*destination_id|.*expires_at)' docs/DATABASE.txt`

Expected: all four implemented tables and the authentication, destination-isolation, and retention fields are documented.

- [ ] **Step 4: Review the diff**

Run: `git diff -- docs/DATABASE.txt`

Expected: only the raw schema draft is replaced; no credentials, executable migration, or unrelated repository content is introduced.
