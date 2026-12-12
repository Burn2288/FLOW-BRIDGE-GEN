-- Media bytes expire; the original work ID/prompt/price lineage remains history.
-- No media store, financial authority or fabricated legacy price is introduced.
ALTER TABLE image_works ALTER COLUMN image DROP NOT NULL;
