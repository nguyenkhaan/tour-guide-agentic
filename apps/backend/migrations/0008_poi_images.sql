-- Migration 0008: Verified POI images catalog table.
-- Source of truth: docs/design/database.md, AGENTS.md §5 (Data truthfulness), D-14, D-18.
-- Creates schema and constraints only; never inserts fabricated image URLs.

CREATE TABLE poi_images (
    poi_image_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    destination_id VARCHAR(64) NOT NULL,
    poi_id VARCHAR(128) NOT NULL,
    image_url TEXT NULL,
    object_key VARCHAR(500) NULL,
    caption_vi TEXT NULL,
    caption_en TEXT NULL,
    source_url TEXT NULL,
    license VARCHAR(128) NULL,
    attribution VARCHAR(255) NULL,
    image_status VARCHAR(32) NOT NULL DEFAULT 'unverified',
    verified_at TIMESTAMPTZ NULL,
    is_primary BOOLEAN NOT NULL DEFAULT FALSE,
    display_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_poi_images_status
        CHECK (image_status IN ('verified', 'unverified', 'unavailable')),
    CONSTRAINT ck_poi_images_verified_requires_source
        CHECK (
            image_status <> 'verified'
            OR (
                (image_url IS NOT NULL OR object_key IS NOT NULL)
                AND source_url IS NOT NULL
                AND license IS NOT NULL
                AND verified_at IS NOT NULL
            )
        ),
    CONSTRAINT ck_poi_images_display_order
        CHECK (display_order >= 0)
);

CREATE INDEX idx_poi_images_dest_poi
    ON poi_images (destination_id, poi_id, is_primary DESC, display_order ASC);

CREATE UNIQUE INDEX uq_poi_images_primary_per_poi
    ON poi_images (destination_id, poi_id)
    WHERE is_primary = TRUE;

-- D-18: Revoke Data API role access; FastAPI is the sole database client.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon')
       AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE poi_images FROM anon, authenticated';
    ELSE
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
            EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE poi_images FROM anon';
        END IF;
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
            EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE poi_images FROM authenticated';
        END IF;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        EXECUTE 'REVOKE ALL PRIVILEGES ON TABLE poi_images FROM service_role';
    END IF;
END
$$;
