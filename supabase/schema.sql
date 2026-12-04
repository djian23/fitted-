-- Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Brands (marques prospectées)
CREATE TABLE IF NOT EXISTS brands (
  id               UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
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
  source           TEXT,  -- 'google_maps','data_gouv','ad_library','instagram'
  score            INTEGER DEFAULT 0,
  status           TEXT DEFAULT 'discovered',
  -- discovered | qualified | contacted | replied | meeting | signed
  notes            TEXT,
  enriched_at      TIMESTAMPTZ,
  created_at       TIMESTAMPTZ DEFAULT NOW(),
  updated_at       TIMESTAMPTZ DEFAULT NOW()
);

-- Creators (influenceurs)
CREATE TABLE IF NOT EXISTS creators (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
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
  -- discovered | qualified | contacted | replied | registered
  last_scraped_at     TIMESTAMPTZ,
  created_at          TIMESTAMPTZ DEFAULT NOW(),
  updated_at          TIMESTAMPTZ DEFAULT NOW()
);

-- Sequences (templates de campagne email/DM)
CREATE TABLE IF NOT EXISTS sequences (
  id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  nom         TEXT NOT NULL,
  target_type TEXT NOT NULL,  -- 'brand' | 'creator'
  canal       TEXT NOT NULL,  -- 'email' | 'instagram_dm'
  steps       JSONB NOT NULL,
  -- [{step: 1, delay_days: 0, subject: "...", body: "..."}, ...]
  active      BOOLEAN DEFAULT TRUE,
  created_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Prospect sequences (suivi par prospect)
CREATE TABLE IF NOT EXISTS prospect_sequences (
  id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  sequence_id   UUID REFERENCES sequences(id),
  brand_id      UUID REFERENCES brands(id),
  creator_id    UUID REFERENCES creators(id),
  current_step  INTEGER DEFAULT 0,
  status        TEXT DEFAULT 'active',
  -- active | replied | unsubscribed | completed
  started_at    TIMESTAMPTZ DEFAULT NOW(),
  next_send_at  TIMESTAMPTZ,
  updated_at    TIMESTAMPTZ DEFAULT NOW(),
  CONSTRAINT one_target CHECK (
    (brand_id IS NOT NULL AND creator_id IS NULL) OR
    (brand_id IS NULL AND creator_id IS NOT NULL)
  )
);

-- Messages (envoyés + reçus)
CREATE TABLE IF NOT EXISTS messages (
  id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  type          TEXT NOT NULL,       -- 'email' | 'instagram_dm'
  direction     TEXT NOT NULL,       -- 'outbound' | 'inbound'
  brand_id      UUID REFERENCES brands(id),
  creator_id    UUID REFERENCES creators(id),
  sequence_id   UUID REFERENCES sequences(id),
  step          INTEGER,
  subject       TEXT,
  body          TEXT NOT NULL,
  external_id   TEXT,                -- message-id Gmail ou DM id Instagram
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
CREATE INDEX IF NOT EXISTS idx_messages_brand   ON messages(brand_id);
CREATE INDEX IF NOT EXISTS idx_messages_creator ON messages(creator_id);
CREATE INDEX IF NOT EXISTS idx_messages_sent    ON messages(sent_at DESC);
CREATE INDEX IF NOT EXISTS idx_ps_next_send     ON prospect_sequences(next_send_at)
  WHERE status = 'active';

-- Updated_at automatique
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER brands_updated_at
  BEFORE UPDATE ON brands
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER creators_updated_at
  BEFORE UPDATE ON creators
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER prospect_sequences_updated_at
  BEFORE UPDATE ON prospect_sequences
  FOR EACH ROW EXECUTE FUNCTION set_updated_at();
