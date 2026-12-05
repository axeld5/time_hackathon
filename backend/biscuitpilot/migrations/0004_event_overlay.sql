-- 0004: event overlay (feat/eurostat-model, prescribe/events.py, `bp verify-signals`).

-- source check: only 'verified' signals feed the live event overlay;
-- source_published = publication date read on the source page; effect '' = derived from kind
ALTER TABLE {DB}.external_signals ADD COLUMN IF NOT EXISTS verification_status String DEFAULT 'unverified';
ALTER TABLE {DB}.external_signals ADD COLUMN IF NOT EXISTS verification_note String DEFAULT '';
ALTER TABLE {DB}.external_signals ADD COLUMN IF NOT EXISTS source_published Nullable(Date);
ALTER TABLE {DB}.external_signals ADD COLUMN IF NOT EXISTS effect String DEFAULT '';

-- JSON list of the applied signals, 1 if the proposal's inputs were adjusted
ALTER TABLE {DB}.procurement_proposals ADD COLUMN IF NOT EXISTS events String DEFAULT '[]';
ALTER TABLE {DB}.procurement_proposals ADD COLUMN IF NOT EXISTS event_adjusted UInt8 DEFAULT 0;
