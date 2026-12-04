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

-- ── Analyse par IA (modèles gratuits) ─────────────────────────────────────────
ALTER TABLE brands
  ADD COLUMN IF NOT EXISTS score_ia     INTEGER,      -- adéquation jugée par l'IA, sur 100
  ADD COLUMN IF NOT EXISTS analyse_ia   TEXT,         -- en une phrase : pourquoi
  ADD COLUMN IF NOT EXISTS accroche_ia  TEXT,         -- première phrase personnalisée
  ADD COLUMN IF NOT EXISTS analysed_at  TIMESTAMPTZ;
ALTER TABLE creators
  ADD COLUMN IF NOT EXISTS score_ia     INTEGER,
  ADD COLUMN IF NOT EXISTS analyse_ia   TEXT,
  ADD COLUMN IF NOT EXISTS accroche_ia  TEXT,
  ADD COLUMN IF NOT EXISTS analysed_at  TIMESTAMPTZ;

-- Nombre de créateurs qui ont déjà cité la marque dans une collaboration (signal d'achat le plus fort)
ALTER TABLE brands ADD COLUMN IF NOT EXISTS cite_par_createurs INTEGER DEFAULT 0;

-- Mots repérés dans la bio / le site qui signalent un bon prospect (« code promo », « collab »…)
ALTER TABLE brands   ADD COLUMN IF NOT EXISTS signaux TEXT[];
ALTER TABLE creators ADD COLUMN IF NOT EXISTS signaux TEXT[];

-- ── Score sur 100 ─────────────────────────────────────────────────────────────
-- Une seule définition, utilisée par le robot (worker) et par le mode démo.
-- Marque : joignable (30) · boutique en ligne (20) · publicité (20) · audience (12) · profil (18)
CREATE OR REPLACE FUNCTION brand_score_base(b brands) RETURNS INTEGER LANGUAGE sql STABLE AS $$
  SELECT LEAST(100,
      LEAST(30, CASE WHEN b.email_decideur IS NOT NULL THEN 20 WHEN b.email_contact IS NOT NULL THEN 12 ELSE 0 END
              + CASE WHEN b.instagram_handle IS NOT NULL THEN 6 ELSE 0 END
              + CASE WHEN b.telephone IS NOT NULL THEN 4 ELSE 0 END
              + CASE WHEN b.prenom_decideur IS NOT NULL THEN 4 ELSE 0 END)
    + CASE WHEN b.domaine IS NOT NULL THEN 5 ELSE 0 END
    + CASE WHEN COALESCE(b.est_ecommerce, FALSE) THEN 12 ELSE 0 END
    + CASE WHEN b.plateforme IN ('Shopify', 'WooCommerce', 'PrestaShop', 'WiziShop', 'Magento', 'BigCommerce') THEN 3 ELSE 0 END
    + CASE WHEN COALESCE(b.a_pub_meta, FALSE) THEN 14 ELSE 0 END
    + CASE WHEN COALESCE(b.nb_pubs_meta, 0) >= 5 THEN 6 WHEN COALESCE(b.nb_pubs_meta, 0) >= 2 THEN 3 ELSE 0 END
    + CASE WHEN b.instagram_followers BETWEEN 1000 AND 300000 THEN 12
           WHEN b.instagram_followers > 300000 THEN 6
           WHEN b.instagram_followers > 0 THEN 4 ELSE 0 END
    + CASE WHEN b.secteur IS NOT NULL THEN 6 ELSE 0 END
    + CASE WHEN b.ville IS NOT NULL THEN 2 ELSE 0 END
    + CASE WHEN b.description IS NOT NULL THEN 2 ELSE 0 END
    + CASE WHEN b.chiffre_affaires BETWEEN 100000 AND 50000000 THEN 6
           WHEN b.effectif IS NOT NULL OR b.chiffre_affaires IS NOT NULL THEN 3 ELSE 0 END
    + CASE WHEN b.note_google >= 4.3 THEN 2 ELSE 0 END
    + LEAST(10, 3 * COALESCE(cardinality(b.signaux), 0))
    + CASE WHEN COALESCE(b.cite_par_createurs, 0) >= 3 THEN 12 WHEN COALESCE(b.cite_par_createurs, 0) > 0 THEN 8 ELSE 0 END)::INTEGER
$$;

-- Créateur : taille micro (15) · engagement (25) · vues (10) · joignable (15) · partenariats (10) · actif (15) · France (5) · niche (5)
CREATE OR REPLACE FUNCTION creator_score_base(c creators) RETURNS INTEGER LANGUAGE sql STABLE AS $$
  SELECT LEAST(100,
      CASE WHEN c.followers BETWEEN 5000 AND 100000 THEN 15
           WHEN c.followers BETWEEN 2000 AND 250000 THEN 8 ELSE 0 END
    + LEAST(25, ROUND(COALESCE(c.engagement_rate, 0) * 5))
    + CASE WHEN COALESCE(c.avg_views, 0) >= GREATEST(5000, COALESCE(c.followers, 0) * 0.3) THEN 10
           WHEN COALESCE(c.avg_views, 0) >= 2000 THEN 5 ELSE 0 END
    + CASE WHEN c.email IS NOT NULL THEN 15
           WHEN c.website IS NOT NULL OR c.liens IS NOT NULL THEN 4 ELSE 0 END
    + CASE WHEN COALESCE(c.partenariats_count, 0) >= 3 THEN 10 WHEN COALESCE(c.partenariats_count, 0) > 0 THEN 6 ELSE 0 END
    + CASE WHEN c.dernier_post_at > NOW() - interval '14 days' THEN 10
           WHEN c.dernier_post_at > NOW() - interval '45 days' THEN 5 ELSE 0 END
    + CASE WHEN COALESCE(c.posts_par_semaine, 0) >= 2 THEN 5 WHEN COALESCE(c.posts_par_semaine, 0) >= 1 THEN 2 ELSE 0 END
    + CASE WHEN c.pays = 'FR' THEN 5 ELSE 0 END
    + CASE WHEN c.niche IS NOT NULL THEN 5 ELSE 0 END
    + LEAST(10, 3 * COALESCE(cardinality(c.signaux), 0)))::INTEGER
$$;

-- Score final : la règle ci-dessus, affinée par l'avis de l'IA quand il existe (60 / 40).
CREATE OR REPLACE FUNCTION brand_score(b brands) RETURNS INTEGER LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN b.score_ia IS NULL THEN brand_score_base(b)
              ELSE ROUND(brand_score_base(b) * 0.6 + b.score_ia * 0.4)::INTEGER END
$$;
CREATE OR REPLACE FUNCTION creator_score(c creators) RETURNS INTEGER LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN c.score_ia IS NULL THEN creator_score_base(c)
              ELSE ROUND(creator_score_base(c) * 0.6 + c.score_ia * 0.4)::INTEGER END
$$;

ALTER TABLE sequences ALTER COLUMN auto_score_min SET DEFAULT 50;

-- Passage du score sur 5 au score sur 100 (une seule fois)
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM settings WHERE key = 'migration_score_100') THEN
    UPDATE brands   SET score = score * 20 WHERE score BETWEEN 1 AND 5;
    UPDATE creators SET score = score * 20 WHERE score BETWEEN 1 AND 5;
    UPDATE sequences SET auto_score_min = auto_score_min * 20 WHERE auto_score_min BETWEEN 1 AND 5;
    INSERT INTO settings (key, value) VALUES ('migration_score_100', '{"done": true}');
  END IF;
END $$;

-- ── Liste d'exclusion permanente (STOP, refus, rebond définitif, suppression) ─
-- Vérifiée avant tout import et tout envoi : un prospect exclu n'est plus jamais recontacté.
CREATE TABLE IF NOT EXISTS suppressions (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kind       TEXT NOT NULL CHECK (kind IN ('email', 'domain', 'instagram')),
  value      TEXT NOT NULL,              -- en minuscules, sans @ pour Instagram
  reason     TEXT,                       -- stop, refus, rebond, suppression, manuel
  created_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (kind, value)
);

-- ── Rendement des mots-clés ────────────────────────────────────────────────
-- Une ligne par mot-clé et par passage : permet de faire tourner les mots-clés,
-- de reprendre à la page suivante et de garder ceux qui ramènent des prospects qualifiés.
CREATE TABLE IF NOT EXISTS keyword_runs (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  search_id   UUID,
  target      TEXT,                      -- brand / creator
  domaine     TEXT,
  source      TEXT,                      -- instagram_hashtag, instagram_search, google_maps, meta_ads, registre
  keyword     TEXT NOT NULL,
  next_cursor TEXT,                      -- page suivante à reprendre au prochain passage
  calls       INTEGER DEFAULT 0,         -- appels (payants) consommés
  found       INTEGER DEFAULT 0,
  new_count   INTEGER DEFAULT 0,
  excluded    INTEGER DEFAULT 0,         -- écartés par les mots-clés négatifs
  ran_at      TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_keyword_runs ON keyword_runs(source, domaine, keyword, ran_at DESC);

ALTER TABLE brands
  ADD COLUMN IF NOT EXISTS source_keyword TEXT,
  ADD COLUMN IF NOT EXISTS exclusion      TEXT;   -- raison d'exclusion automatique (revendeur, agence, média…)
ALTER TABLE creators
  ADD COLUMN IF NOT EXISTS source_keyword TEXT,
  ADD COLUMN IF NOT EXISTS exclusion      TEXT;

-- ── Réponses à traiter et affaires ────────────────────────────────────────────
-- Une réponse positive ou neutre reste « à traiter » tant qu'on n'a pas répondu ou cliqué « Traité ».
ALTER TABLE messages ADD COLUMN IF NOT EXISTS handled_at TIMESTAMPTZ;
-- Affaire en cours avec une marque : montant de la campagne, commission Fitted, probabilité, date visée.
ALTER TABLE brands
  ADD COLUMN IF NOT EXISTS montant_estime   INTEGER,        -- € HT, budget de la campagne
  ADD COLUMN IF NOT EXISTS commission_pct   NUMERIC(4,1),   -- part Fitted, en %
  ADD COLUMN IF NOT EXISTS probabilite      INTEGER,        -- 0-100 ; vide = selon l'étape
  ADD COLUMN IF NOT EXISTS signature_prevue DATE,
  ADD COLUMN IF NOT EXISTS motif_perte      TEXT;
ALTER TABLE creators ADD COLUMN IF NOT EXISTS motif_perte TEXT;

-- ── Contrats et signature électronique simple (eIDAS, art. 1366-1367 du Code civil) ──
-- Le dossier de preuve : document figé et son empreinte SHA-256, code à usage unique envoyé par email,
-- horodatage serveur, adresse IP, navigateur, nom saisi, signature dessinée, consentement, journal.
CREATE TABLE IF NOT EXISTS contract_templates (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  slug        TEXT UNIQUE,                       -- modèles fournis par défaut ; NULL pour un modèle créé à la main
  kind        TEXT NOT NULL DEFAULT 'marque',    -- marque | tripartite | createur
  titre       TEXT NOT NULL,
  description TEXT,
  body        TEXT NOT NULL,                     -- markdown simple avec variables {{marque.nom}}
  signers     TEXT[] NOT NULL DEFAULT '{fitted,marque}',
  active      BOOLEAN NOT NULL DEFAULT TRUE,
  created_at  TIMESTAMPTZ DEFAULT NOW(),
  updated_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS contracts (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  template_id  UUID REFERENCES contract_templates(id) ON DELETE SET NULL,
  kind         TEXT NOT NULL DEFAULT 'marque',
  brand_id     UUID REFERENCES brands(id)   ON DELETE SET NULL,
  creator_id   UUID REFERENCES creators(id) ON DELETE SET NULL,
  match_id     UUID REFERENCES matches(id)  ON DELETE SET NULL,
  titre        TEXT NOT NULL,
  body         TEXT NOT NULL,                    -- brouillon : avec variables ; envoyé : texte figé
  variables    JSONB NOT NULL DEFAULT '{}',
  parties      JSONB NOT NULL DEFAULT '[]',      -- signataires prévus (rôle, nom, email) tant que c'est un brouillon
  sha256       TEXT,                             -- empreinte du texte figé à l'envoi
  status       TEXT NOT NULL DEFAULT 'draft'
               CHECK (status IN ('draft', 'sent', 'signed', 'declined', 'cancelled', 'expired')),
  cancel_reason TEXT,
  created_at   TIMESTAMPTZ DEFAULT NOW(),
  updated_at   TIMESTAMPTZ DEFAULT NOW(),
  sent_at      TIMESTAMPTZ,
  signed_at    TIMESTAMPTZ,
  declined_at  TIMESTAMPTZ,
  cancelled_at TIMESTAMPTZ,
  expires_at   TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_contracts_status  ON contracts(status, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_contracts_brand   ON contracts(brand_id);
CREATE INDEX IF NOT EXISTS idx_contracts_creator ON contracts(creator_id);

CREATE TABLE IF NOT EXISTS contract_signers (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  contract_id     UUID NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
  role            TEXT NOT NULL CHECK (role IN ('fitted', 'marque', 'createur')),
  ordre           INTEGER NOT NULL DEFAULT 0,
  nom             TEXT NOT NULL,
  email           TEXT NOT NULL,
  token_hash      TEXT UNIQUE,                   -- SHA-256 du lien personnel (le lien n'est jamais stocké)
  doc_token_hash  TEXT UNIQUE,                   -- SHA-256 du lien envoyé avec le document final
  status          TEXT NOT NULL DEFAULT 'pending', -- pending | viewed | signed | declined
  otp_hash        TEXT,
  otp_expires     TIMESTAMPTZ,
  otp_attempts    INTEGER NOT NULL DEFAULT 0,    -- codes faux ; bloqué à 5
  otp_sent_count  INTEGER NOT NULL DEFAULT 0,    -- codes envoyés dans la tranche de 10 minutes en cours
  otp_window_at   TIMESTAMPTZ,
  otp_verified_at TIMESTAMPTZ,
  locked_at       TIMESTAMPTZ,
  viewed_at       TIMESTAMPTZ,
  signed_at       TIMESTAMPTZ,
  ip              TEXT,
  user_agent      TEXT,
  signature_png   TEXT,                          -- data URL PNG, 200 Ko au plus
  nom_saisi       TEXT,
  consent_text    TEXT,
  method          TEXT,                          -- email_otp | crm
  declined_at     TIMESTAMPTZ,
  decline_reason  TEXT,
  created_at      TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_contract_signers_contract ON contract_signers(contract_id, ordre);

CREATE TABLE IF NOT EXISTS contract_events (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  contract_id UUID NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
  signer_id   UUID REFERENCES contract_signers(id) ON DELETE SET NULL,
  type        TEXT NOT NULL,   -- created | sent | viewed | otp_sent | otp_verified | otp_failed | locked | signed | declined | cancelled | completed | expired | reminded
  detail      TEXT,
  ip          TEXT,
  user_agent  TEXT,
  created_at  TIMESTAMPTZ DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS idx_contract_events ON contract_events(contract_id, created_at);

-- File d'envoi des emails de contrat (invitation, code, confirmation) : envoyés par le worker,
-- hors séquences et hors boîte Messages du CRM.
CREATE TABLE IF NOT EXISTS contract_mails (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  contract_id UUID NOT NULL REFERENCES contracts(id) ON DELETE CASCADE,
  signer_id   UUID REFERENCES contract_signers(id) ON DELETE SET NULL,
  kind        TEXT NOT NULL,                     -- invite | reminder | otp | completed
  to_email    TEXT NOT NULL,
  to_name     TEXT,
  subject     TEXT NOT NULL,
  body        TEXT NOT NULL,
  redact      TEXT[],                            -- code et lien à effacer du corps une fois l'email traité
  status      TEXT NOT NULL DEFAULT 'queued',    -- queued | sent | failed
  error       TEXT,
  created_at  TIMESTAMPTZ DEFAULT NOW(),
  sent_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_contract_mails_queue ON contract_mails(status, created_at) WHERE status = 'queued';

DO $$ BEGIN
  CREATE TRIGGER contracts_updated_at BEFORE UPDATE ON contracts
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
  CREATE TRIGGER contract_templates_updated_at BEFORE UPDATE ON contract_templates
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
