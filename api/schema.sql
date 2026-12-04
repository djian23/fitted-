-- Appliqué automatiquement au démarrage de l'API (idempotent).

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


-- ───────────────────────── CRM v2 ─────────────────────────

-- Recherches lancées depuis le dashboard (par domaine)
CREATE TABLE IF NOT EXISTS searches (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  target        TEXT NOT NULL,                 -- brand | creator
  domaine       TEXT NOT NULL,                 -- slug du domaine (mode, beaute, ...)
  keywords      TEXT[] NOT NULL DEFAULT '{}',
  ville         TEXT,
  sources       TEXT[] NOT NULL DEFAULT '{}',
  followers_min INTEGER,
  followers_max INTEGER,
  max_results   INTEGER NOT NULL DEFAULT 30,
  recurrente    BOOLEAN NOT NULL DEFAULT FALSE,
  status        TEXT NOT NULL DEFAULT 'pending',
  checked_count INTEGER NOT NULL DEFAULT 0,
  found_count   INTEGER NOT NULL DEFAULT 0,
  new_count     INTEGER NOT NULL DEFAULT 0,
  details       JSONB NOT NULL DEFAULT '{}',
  error         TEXT,
  created_at    TIMESTAMPTZ DEFAULT NOW(),
  started_at    TIMESTAMPTZ,
  finished_at   TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_searches_status ON searches(status, created_at);

ALTER TABLE brands
  ADD COLUMN IF NOT EXISTS search_id           UUID,
  ADD COLUMN IF NOT EXISTS meta_page_id        TEXT,
  ADD COLUMN IF NOT EXISTS instagram_pk        TEXT,
  ADD COLUMN IF NOT EXISTS instagram_followers INTEGER,
  ADD COLUMN IF NOT EXISTS telephone           TEXT,
  ADD COLUMN IF NOT EXISTS scored_at           TIMESTAMPTZ;

ALTER TABLE creators
  ADD COLUMN IF NOT EXISTS search_id  UUID,
  ADD COLUMN IF NOT EXISTS source_tag TEXT,
  ADD COLUMN IF NOT EXISTS scored_at  TIMESTAMPTZ;
ALTER TABLE creators ALTER COLUMN pays DROP DEFAULT;

-- Infos complémentaires récupérées par les recherches
ALTER TABLE brands
  ADD COLUMN IF NOT EXISTS categorie   TEXT,
  ADD COLUMN IF NOT EXISTS description TEXT,
  ADD COLUMN IF NOT EXISTS adresse     TEXT,
  ADD COLUMN IF NOT EXISTS note_google NUMERIC(2,1),
  ADD COLUMN IF NOT EXISTS avis_google INTEGER;
ALTER TABLE creators
  ADD COLUMN IF NOT EXISTS telephone   TEXT,
  ADD COLUMN IF NOT EXISTS categorie   TEXT,
  ADD COLUMN IF NOT EXISTS est_verifie BOOLEAN DEFAULT FALSE;

-- Tout ce qui aide à décider et à personnaliser le premier message
ALTER TABLE brands
  ADD COLUMN IF NOT EXISTS tiktok_handle    TEXT,
  ADD COLUMN IF NOT EXISTS facebook_url     TEXT,
  ADD COLUMN IF NOT EXISTS contact_url      TEXT,
  ADD COLUMN IF NOT EXISTS plateforme       TEXT,       -- Shopify, WooCommerce…
  ADD COLUMN IF NOT EXISTS code_postal      TEXT,
  ADD COLUMN IF NOT EXISTS google_maps_url  TEXT,
  ADD COLUMN IF NOT EXISTS nb_pubs_meta     INTEGER,    -- publicités actives repérées
  ADD COLUMN IF NOT EXISTS effectif         TEXT,       -- tranche du registre
  ADD COLUMN IF NOT EXISTS chiffre_affaires BIGINT,
  ADD COLUMN IF NOT EXISTS annee_ca         INTEGER;
ALTER TABLE creators
  ADD COLUMN IF NOT EXISTS tiktok_handle     TEXT,
  ADD COLUMN IF NOT EXISTS youtube_url       TEXT,
  ADD COLUMN IF NOT EXISTS liens             TEXT[],
  ADD COLUMN IF NOT EXISTS hashtags          TEXT[],
  ADD COLUMN IF NOT EXISTS dernier_post_at   TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS posts_par_semaine NUMERIC(4,1),
  ADD COLUMN IF NOT EXISTS part_reels        INTEGER,   -- % de vidéos dans les dernières publications
  ADD COLUMN IF NOT EXISTS enriched_at       TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_brands_secteur  ON brands(secteur);
CREATE INDEX IF NOT EXISTS idx_creators_niche  ON creators(niche);
CREATE INDEX IF NOT EXISTS idx_brands_search   ON brands(search_id);
CREATE INDEX IF NOT EXISTS idx_creators_search ON creators(search_id);

-- Une marque = un site / un SIREN / une page Meta / un compte Instagram
DO $$ BEGIN
  CREATE UNIQUE INDEX IF NOT EXISTS uq_brands_domaine ON brands(lower(domaine)) WHERE domaine IS NOT NULL;
  CREATE UNIQUE INDEX IF NOT EXISTS uq_brands_siren   ON brands(siren) WHERE siren IS NOT NULL;
  CREATE UNIQUE INDEX IF NOT EXISTS uq_brands_meta    ON brands(meta_page_id) WHERE meta_page_id IS NOT NULL;
EXCEPTION WHEN unique_violation THEN
  RAISE NOTICE 'Doublons de marques existants : index uniques non créés';
END $$;

-- Comptes Instagram déjà vérifiés (évite de repayer un appel pour un profil hors cible)
CREATE TABLE IF NOT EXISTS instagram_checked (
  handle     TEXT PRIMARY KEY,
  followers  INTEGER,
  verdict    TEXT,
  checked_at TIMESTAMPTZ DEFAULT NOW()
);

-- Réglages (mail, clés d'API) ; les secrets sont chiffrés par l'API
CREATE TABLE IF NOT EXISTS settings (
  key        TEXT PRIMARY KEY,
  value      JSONB NOT NULL DEFAULT '{}',
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Séquences : envoi automatique
ALTER TABLE sequences
  ADD COLUMN IF NOT EXISTS auto_enroll    BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS auto_domaine   TEXT,
  ADD COLUMN IF NOT EXISTS auto_score_min INTEGER NOT NULL DEFAULT 3;

ALTER TABLE prospect_sequences
  ADD COLUMN IF NOT EXISTS attempts   INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS last_error TEXT;
DO $$ BEGIN
  CREATE UNIQUE INDEX IF NOT EXISTS uq_ps_brand   ON prospect_sequences(sequence_id, brand_id)   WHERE brand_id IS NOT NULL;
  CREATE UNIQUE INDEX IF NOT EXISTS uq_ps_creator ON prospect_sequences(sequence_id, creator_id) WHERE creator_id IS NOT NULL;
EXCEPTION WHEN unique_violation THEN
  RAISE NOTICE 'Doublons d''inscriptions existants : index uniques non créés';
END $$;

-- Messages : file d'envoi, fil de discussion, sentiment des réponses
ALTER TABLE messages
  ADD COLUMN IF NOT EXISTS status     TEXT NOT NULL DEFAULT 'sent',  -- queued | sent | failed | bounced | received
  ADD COLUMN IF NOT EXISTS error      TEXT,
  ADD COLUMN IF NOT EXISTS thread_ref TEXT,
  ADD COLUMN IF NOT EXISTS to_email   TEXT,
  ADD COLUMN IF NOT EXISTS from_email TEXT,
  ADD COLUMN IF NOT EXISTS sentiment  TEXT;                          -- positive | negative | neutral | auto | bounce
CREATE INDEX IF NOT EXISTS idx_messages_external ON messages(external_id);
CREATE INDEX IF NOT EXISTS idx_messages_thread   ON messages(thread_ref);
CREATE INDEX IF NOT EXISTS idx_messages_brand    ON messages(brand_id);
CREATE INDEX IF NOT EXISTS idx_messages_creator  ON messages(creator_id);
CREATE INDEX IF NOT EXISTS idx_messages_queue    ON messages(status) WHERE status = 'queued';

-- Journal d'activité d'un prospect (notes, changements de statut…)
CREATE TABLE IF NOT EXISTS activities (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_id   UUID REFERENCES brands(id)   ON DELETE CASCADE,
  creator_id UUID REFERENCES creators(id) ON DELETE CASCADE,
  type       TEXT NOT NULL,               -- note | status | sequence | match | system
  body       TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_activities_brand   ON activities(brand_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_activities_creator ON activities(creator_id, created_at DESC);

-- Relances / tâches
CREATE TABLE IF NOT EXISTS tasks (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_id   UUID REFERENCES brands(id)   ON DELETE CASCADE,
  creator_id UUID REFERENCES creators(id) ON DELETE CASCADE,
  title      TEXT NOT NULL,
  due_date   DATE NOT NULL DEFAULT CURRENT_DATE,
  done_at    TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_tasks_open ON tasks(due_date) WHERE done_at IS NULL;

-- Matching marque ↔ créateur
CREATE TABLE IF NOT EXISTS matches (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_id   UUID NOT NULL REFERENCES brands(id)   ON DELETE CASCADE,
  creator_id UUID NOT NULL REFERENCES creators(id) ON DELETE CASCADE,
  score      INTEGER NOT NULL DEFAULT 0,
  status     TEXT NOT NULL DEFAULT 'proposed',   -- proposed | accepted | declined | live | done
  note       TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (brand_id, creator_id)
);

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

DO $$ BEGIN
  CREATE TRIGGER matches_updated_at BEFORE UPDATE ON matches
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
