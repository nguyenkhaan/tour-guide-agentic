-- Rollback for 0008_poi_images.sql
-- Drops only the indexes and table created by 0008_poi_images.sql.

DROP INDEX IF EXISTS uq_poi_images_primary_per_poi;
DROP INDEX IF EXISTS idx_poi_images_dest_poi;
DROP TABLE IF EXISTS poi_images;
