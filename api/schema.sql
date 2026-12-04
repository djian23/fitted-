-- À exécuter dans Railway Postgres (via la console SQL Railway)

-- Brands (marques prospectées)
CREATE TABLE IF NOT EXISTS brands (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  siren            VARCHAR(9),
  nom              TEXT NOT NULL,
  domaine          TEXT,
  instagram_handle TEXT,
  linkedin_url     TEXT,
  email_contact    TEXT,
  email_decideur   TEXT,
  prenom_decideur  TEXT,
  nom_decideur     TEXT,
  secteur          TEXT,
  code_naf         VARCHAR(6),
  ville            TEXT,
  date_creation    DATE,
  est_ecommerce    BOOLEAN DEFAULT FALSE,
  a_pub_meta       BOOLEAN DEFAULT FALSE,
  source           TEXT,
  score            INTEGER DEFAULT 0,
  status           TEXT DEFAULT 'discovered',
  notes            TEXT,
  enriched_at      TIMESTAMPTZ,
  created_at       TIMESTAMPTZ DEFAULT NOW(),
  updated_at       TIMESTAMPTZ DEFAULT NOW()
);

-- Creators (influenceurs)
CREATE TABLE IF NOT EXISTS creators (
  id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  instagram_handle    TEXT UNIQUE NOT NULL,
  instagram_pk        TEXT,
  nom                 TEXT,
  email               TEXT,
  bio                 TEXT,
  website             TEXT,
  followers           INTEGER,
  following           INTEGER,
  media_count         INTEGER,
  engagement_rate     DECIMAL(6,3),
  avg_likes           INTEGER,
  avg_comments        INTEGER,
  avg_views           INTEGER,
  niche               TEXT,
  ville               TEXT,
  pays                TEXT DEFAULT 'FR',
  est_business        BOOLEAN DEFAULT FALSE,
  partenariats_count  INTEGER DEFAULT 0,
  marques_partenaires TEXT[],
  score               INTEGER DEFAULT 0,
  status              TEXT DEFAULT 'discovered',
  last_scraped_at     TIMESTAMPTZ,
  created_at          TIMESTAMPTZ DEFAULT NOW(),
  updated_at          TIMESTAMPTZ DEFAULT NOW()
);

-- Sequences
CREATE TABLE IF NOT EXISTS sequences (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  nom         TEXT NOT NULL,
  target_type TEXT NOT NULL,
  canal       TEXT NOT NULL,
  steps       JSONB NOT NULL,
  active      BOOLEAN DEFAULT TRUE,
  created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Prospect sequences
CREATE TABLE IF NOT EXISTS prospect_sequences (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  sequence_id   UUID REFERENCES sequences(id),
  brand_id      UUID REFERENCES brands(id),
  creator_id    UUID REFERENCES creators(id),
  current_step  INTEGER DEFAULT 0,
  status        TEXT DEFAULT 'active',
  started_at    TIMESTAMPTZ DEFAULT NOW(),
  next_send_at  TIMESTAMPTZ,
  updated_at    TIMESTAMPTZ DEFAULT NOW()
);

-- Messages
CREATE TABLE IF NOT EXISTS messages (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  type          TEXT NOT NULL,
  direction     TEXT NOT NULL,
  brand_id      UUID REFERENCES brands(id),
  creator_id    UUID REFERENCES creators(id),
  sequence_id   UUID REFERENCES sequences(id),
  step          INTEGER,
  subject       TEXT,
  body          TEXT NOT NULL,
  external_id   TEXT,
  sent_at       TIMESTAMPTZ,
  opened_at     TIMESTAMPTZ,
  replied_at    TIMESTAMPTZ,
  reply_text    TEXT,
  created_at    TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_brands_status    ON brands(status);
CREATE INDEX IF NOT EXISTS idx_brands_score     ON brands(score DESC);
CREATE INDEX IF NOT EXISTS idx_brands_domaine   ON brands(domaine);
CREATE INDEX IF NOT EXISTS idx_creators_status  ON creators(status);
CREATE INDEX IF NOT EXISTS idx_creators_score   ON creators(score DESC);
CREATE INDEX IF NOT EXISTS idx_creators_handle  ON creators(instagram_handle);
CREATE INDEX IF NOT EXISTS idx_messages_sent    ON messages(sent_at DESC);
CREATE INDEX IF NOT EXISTS idx_ps_next_send     ON prospect_sequences(next_send_at)
  WHERE status = 'active';

-- Demandes de lancement manuel de jobs (dashboard -> worker)
CREATE TABLE IF NOT EXISTS job_requests (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  job          TEXT NOT NULL,
  status       TEXT NOT NULL DEFAULT 'pending',
  error        TEXT,
  requested_at TIMESTAMPTZ DEFAULT NOW(),
  started_at   TIMESTAMPTZ,
  finished_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_job_requests_pending ON job_requests(status, requested_at);

-- Trigger updated_at
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;

DO $$ BEGIN
  CREATE TRIGGER brands_updated_at BEFORE UPDATE ON brands
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TRIGGER creators_updated_at BEFORE UPDATE ON creators
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
  CREATE TRIGGER ps_updated_at BEFORE UPDATE ON prospect_sequences
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
