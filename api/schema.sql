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
-- (redéfinie plus bas, bloc TikTok : un créateur TikTok est noté avec ses chiffres TikTok)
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

-- ── Fiches complètes : identité légale, réseaux, WhatsApp publié, contacts ─────
-- Identité légale (API « Recherche d'entreprises » de l'État) et réseaux supplémentaires
ALTER TABLE brands
  ADD COLUMN IF NOT EXISTS raison_sociale            TEXT,
  ADD COLUMN IF NOT EXISTS siret                     VARCHAR(14),
  ADD COLUMN IF NOT EXISTS adresse_siege             TEXT,
  ADD COLUMN IF NOT EXISTS dirigeant                 TEXT,          -- « Prénom Nom, Président »
  ADD COLUMN IF NOT EXISTS legal_checked_at          TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS youtube_url               TEXT,
  ADD COLUMN IF NOT EXISTS pinterest_url             TEXT,
  ADD COLUMN IF NOT EXISTS instagram_engagement      NUMERIC(6,3),  -- % sur les 12 dernières publications
  ADD COLUMN IF NOT EXISTS instagram_dernier_post_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS instagram_checked_at      TIMESTAMPTZ;
-- WhatsApp : uniquement un numéro PUBLIÉ comme WhatsApp par la marque ou le créateur (lien wa.me, bouton, mention),
-- au format E.164, avec sa source. Aucune vérification automatique auprès de WhatsApp.
ALTER TABLE brands
  ADD COLUMN IF NOT EXISTS whatsapp        TEXT,
  ADD COLUMN IF NOT EXISTS whatsapp_source TEXT;
ALTER TABLE creators
  ADD COLUMN IF NOT EXISTS whatsapp        TEXT,
  ADD COLUMN IF NOT EXISTS whatsapp_source TEXT;
-- Champs saisis à la main dans le CRM : le robot ne les remplace jamais
ALTER TABLE brands   ADD COLUMN IF NOT EXISTS champs_manuels TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE creators ADD COLUMN IF NOT EXISTS champs_manuels TEXT[] NOT NULL DEFAULT '{}';
UPDATE brands SET champs_manuels = ARRAY['nom'] WHERE source = 'manuel' AND champs_manuels = '{}';

-- Contacts d'une marque ou d'un créateur (décideur, agent, attaché de presse…) ; un seul contact principal
CREATE TABLE IF NOT EXISTS contacts (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_id   UUID REFERENCES brands(id)   ON DELETE CASCADE,
  creator_id UUID REFERENCES creators(id) ON DELETE CASCADE,
  nom        TEXT,
  role       TEXT,
  email      TEXT,
  telephone  TEXT,
  whatsapp   TEXT,                        -- E.164, publié comme WhatsApp
  linkedin   TEXT,
  source     TEXT,                        -- fiche, manuel, site, registre…
  principal  BOOLEAN NOT NULL DEFAULT FALSE,
  notes      TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  CHECK ((brand_id IS NULL) <> (creator_id IS NULL))
);
CREATE INDEX IF NOT EXISTS idx_contacts_brand   ON contacts(brand_id);
CREATE INDEX IF NOT EXISTS idx_contacts_creator ON contacts(creator_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_contacts_principal_brand   ON contacts(brand_id)   WHERE principal AND brand_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_contacts_principal_creator ON contacts(creator_id) WHERE principal AND creator_id IS NOT NULL;
DO $$ BEGIN
  CREATE TRIGGER contacts_updated_at BEFORE UPDATE ON contacts
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Le décideur déjà connu sur une fiche marque devient son contact principal (rejouable : seulement les
-- marques sans aucun contact ; supprimer le contact principal vide aussi le décideur de la fiche).
INSERT INTO contacts (brand_id, nom, role, email, source, principal)
SELECT b.id, NULLIF(trim(concat_ws(' ', b.prenom_decideur, b.nom_decideur)), ''), 'Décideur', b.email_decideur, 'fiche', TRUE
FROM brands b
WHERE (b.prenom_decideur IS NOT NULL OR b.nom_decideur IS NOT NULL OR b.email_decideur IS NOT NULL)
  AND NOT EXISTS (SELECT 1 FROM contacts c WHERE c.brand_id = b.id);

-- Étape « WhatsApp » d'une séquence : une tâche avec le lien prérempli, envoyé par un humain
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS link TEXT;

-- ── Formulaires de qualification (docs/equipe/formulaires.md) ─────────────────
-- Un formulaire = des questions (types, correspondances vers la fiche, points) et des réglages (seuil, rendez-vous…).
CREATE TABLE IF NOT EXISTS forms (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  slug        TEXT UNIQUE,                       -- modèles fournis par défaut ; NULL pour un formulaire créé à la main
  public_slug TEXT UNIQUE,                       -- lien générique /f/public/<public_slug> (leads entrants)
  target      TEXT NOT NULL CHECK (target IN ('brand', 'creator')),
  titre       TEXT NOT NULL,
  intro       TEXT,
  questions   JSONB NOT NULL DEFAULT '[]',
  settings    JSONB NOT NULL DEFAULT '{}',       -- seuil, fin, rendez_vous, public, tache, alerte
  is_default  BOOLEAN NOT NULL DEFAULT FALSE,    -- formulaire de {lien_formulaire} pour sa cible
  active      BOOLEAN NOT NULL DEFAULT TRUE,
  created_at  TIMESTAMPTZ DEFAULT NOW(),
  updated_at  TIMESTAMPTZ DEFAULT NOW()
);
DO $$ BEGIN
  CREATE UNIQUE INDEX IF NOT EXISTS uq_forms_default ON forms(target) WHERE is_default AND active;
EXCEPTION WHEN unique_violation THEN NULL; END $$;
DO $$ BEGIN
  CREATE TRIGGER forms_updated_at BEFORE UPDATE ON forms FOR EACH ROW EXECUTE FUNCTION set_updated_at();
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- Lien personnel envoyé à un prospect : seule l'empreinte SHA-256 du jeton est stockée.
CREATE TABLE IF NOT EXISTS form_links (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  form_id      UUID NOT NULL REFERENCES forms(id) ON DELETE CASCADE,
  brand_id     UUID REFERENCES brands(id)   ON DELETE CASCADE,
  creator_id   UUID REFERENCES creators(id) ON DELETE CASCADE,
  token_hash   TEXT NOT NULL UNIQUE,
  channel      TEXT NOT NULL DEFAULT 'copie',    -- email | sequence | copie
  status       TEXT NOT NULL DEFAULT 'sent',     -- sent | opened | started | completed
  sent_at      TIMESTAMPTZ DEFAULT NOW(),
  opened_at    TIMESTAMPTZ,
  started_at   TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  expires_at   TIMESTAMPTZ,
  created_at   TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_form_links_form    ON form_links(form_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_form_links_brand   ON form_links(brand_id);
CREATE INDEX IF NOT EXISTS idx_form_links_creator ON form_links(creator_id);

-- Réponses : copie des questions au moment de la réponse, score, ce qui a été reporté sur la fiche.
CREATE TABLE IF NOT EXISTS form_submissions (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  form_id     UUID REFERENCES forms(id) ON DELETE SET NULL,
  link_id     UUID REFERENCES form_links(id) ON DELETE SET NULL,
  brand_id    UUID REFERENCES brands(id)   ON DELETE CASCADE,
  creator_id  UUID REFERENCES creators(id) ON DELETE CASCADE,
  form_titre  TEXT,
  target      TEXT,
  source      TEXT NOT NULL DEFAULT 'lien',      -- lien | public
  answers     JSONB NOT NULL DEFAULT '{}',
  questions   JSONB NOT NULL DEFAULT '[]',
  score       INTEGER,                           -- sur 100 ; NULL si le formulaire ne note pas
  hot         BOOLEAN NOT NULL DEFAULT FALSE,
  applied     JSONB NOT NULL DEFAULT '[]',       -- champs de la fiche remplis ou conservés
  created_new BOOLEAN NOT NULL DEFAULT FALSE,    -- lead entrant : fiche créée par cette réponse
  excluded    TEXT,                              -- dans la liste d'exclusion : rien d'automatique
  consent     BOOLEAN,
  ip_hash     TEXT,                              -- empreinte salée de l'adresse IP, jamais l'adresse
  duration_s  INTEGER,
  seen_at     TIMESTAMPTZ,                       -- alerte « lead chaud » vue dans le CRM
  created_at  TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_form_submissions_form    ON form_submissions(form_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_form_submissions_brand   ON form_submissions(brand_id);
CREATE INDEX IF NOT EXISTS idx_form_submissions_creator ON form_submissions(creator_id);
CREATE INDEX IF NOT EXISTS idx_form_submissions_hot     ON form_submissions(created_at DESC) WHERE hot AND seen_at IS NULL;

-- Anti-spam du lien public : envois par adresse IP (empreinte), purgés après un jour.
CREATE TABLE IF NOT EXISTS form_hits (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  ip_hash    TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_form_hits ON form_hits(ip_hash, created_at);

-- ── Boîte de réception en conversations (une conversation = un prospect) ─────────
-- Report (« Reportée jusqu'au… »), « Traité » d'un lead sans message (formulaire), suggestion de réponse par l'IA.
CREATE TABLE IF NOT EXISTS conversation_state (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_id          UUID REFERENCES brands(id)   ON DELETE CASCADE,
  creator_id        UUID REFERENCES creators(id) ON DELETE CASCADE,
  snoozed_until     TIMESTAMPTZ,                 -- revient dans « À traiter » à cette date
  handled_at        TIMESTAMPTZ,                 -- « Traité » : ce qui est arrivé avant ne compte plus
  suggestion        TEXT,                        -- brouillon proposé par l'IA
  suggestion_status TEXT,                        -- pending | done | failed
  suggestion_error  TEXT,
  suggestion_at     TIMESTAMPTZ,
  updated_at        TIMESTAMPTZ DEFAULT NOW(),
  CHECK ((brand_id IS NULL) <> (creator_id IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_conversation_brand   ON conversation_state(brand_id)   WHERE brand_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_conversation_creator ON conversation_state(creator_id) WHERE creator_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_conversation_suggest ON conversation_state(updated_at) WHERE suggestion_status = 'pending';
-- Réponse écrite depuis la boîte de réception : message auquel elle répond (même fil, In-Reply-To)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS reply_to UUID REFERENCES messages(id) ON DELETE SET NULL;

-- ── Messageries via Unipile : LinkedIn, Instagram, WhatsApp (docs/equipe/unipile.md) ───────────
-- Comptes connectés par le lien Unipile (hosted auth) ; état lu dans sources[].status, pause posée par le robot.
CREATE TABLE IF NOT EXISTS unipile_accounts (
  account_id   TEXT PRIMARY KEY,
  provider     TEXT NOT NULL,                     -- LINKEDIN | INSTAGRAM | WHATSAPP
  name         TEXT,
  username     TEXT,                              -- identifiant public, pseudo ou numéro
  own_id       TEXT,                              -- identifiant du compte chez le réseau : ses propres messages sont ignorés
  status       TEXT NOT NULL DEFAULT 'CONNECTING', -- OK | CONNECTING | CREDENTIALS | ERROR | STOPPED | PERMISSIONS | DELETED
  premium      TEXT[] NOT NULL DEFAULT '{}',      -- LinkedIn : premium, sales_navigator, recruiter
  quotas       JSONB NOT NULL DEFAULT '{}',       -- quotas du jour modifiés à la main (plafonnés)
  blocked      JSONB NOT NULL DEFAULT '{}',       -- action → bloquée jusqu'à (limite du réseau atteinte)
  connected_at TIMESTAMPTZ DEFAULT NOW(),         -- montée en charge : moitié des quotas pendant 7 jours
  paused_until TIMESTAMPTZ,
  pause_reason TEXT,
  next_send_at TIMESTAMPTZ,                       -- envois espacés au hasard, jamais à heure fixe
  updated_at   TIMESTAMPTZ DEFAULT NOW()
);
-- Compteurs du jour (heure de Paris) par compte : invitations, messages, profils consultés, lignes de recherche…
CREATE TABLE IF NOT EXISTS unipile_usage (
  day        DATE NOT NULL,
  account_id TEXT NOT NULL,
  action     TEXT NOT NULL,
  n          INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, account_id, action)
);
-- Événements reçus (webhook ou interrogation) : enregistrés tout de suite, traités par le robot. Clé unique = idempotence.
CREATE TABLE IF NOT EXISTS unipile_events (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  event_key    TEXT NOT NULL UNIQUE,
  kind         TEXT NOT NULL,                     -- message | relation | account_status
  payload      JSONB NOT NULL,
  status       TEXT NOT NULL DEFAULT 'pending',   -- pending | done | ignored | failed
  error        TEXT,
  created_at   TIMESTAMPTZ DEFAULT NOW(),
  processed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_unipile_events_pending ON unipile_events(created_at) WHERE status = 'pending';
-- Invitations LinkedIn envoyées : l'étape message suivante attend leur acceptation
CREATE TABLE IF NOT EXISTS linkedin_invites (
  id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id        TEXT NOT NULL,
  brand_id          UUID REFERENCES brands(id)   ON DELETE CASCADE,
  creator_id        UUID REFERENCES creators(id) ON DELETE CASCADE,
  provider_id       TEXT,
  public_identifier TEXT,
  invitation_id     TEXT,
  note              TEXT,
  status            TEXT NOT NULL DEFAULT 'pending',  -- pending | accepted | expired
  invited_at        TIMESTAMPTZ DEFAULT NOW(),
  accepted_at       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_linkedin_invites_provider ON linkedin_invites(provider_id);
CREATE INDEX IF NOT EXISTS idx_linkedin_invites_public   ON linkedin_invites(lower(public_identifier));
-- Messages LinkedIn / Instagram / WhatsApp passés par Unipile : fil (chat) et compte d'envoi, pour répondre dans le même fil
ALTER TABLE messages
  ADD COLUMN IF NOT EXISTS chat_id    TEXT,
  ADD COLUMN IF NOT EXISTS account_id TEXT,
  ADD COLUMN IF NOT EXISTS variant    TEXT;       -- LinkedIn : invitation | message
CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_id) WHERE chat_id IS NOT NULL;
-- Identifiants réseau mémorisés (évite de reconsulter un profil, limité à ~80 par jour sur LinkedIn)
ALTER TABLE contacts ADD COLUMN IF NOT EXISTS linkedin_id TEXT;
ALTER TABLE brands   ADD COLUMN IF NOT EXISTS linkedin_id TEXT;      -- identifiant de la page entreprise
ALTER TABLE creators ADD COLUMN IF NOT EXISTS instagram_msg_id TEXT; -- provider_messaging_id Instagram (Unipile)
-- Options propres à certaines sources (LinkedIn : tranches d'effectif, recherche des décideurs)
ALTER TABLE searches ADD COLUMN IF NOT EXISTS options JSONB NOT NULL DEFAULT '{}';
-- Liste d'exclusion : profils LinkedIn (identifiant public) et numéros WhatsApp (E.164) en plus
ALTER TABLE suppressions DROP CONSTRAINT IF EXISTS suppressions_kind_check;
ALTER TABLE suppressions ADD CONSTRAINT suppressions_kind_check
  CHECK (kind IN ('email', 'domain', 'instagram', 'linkedin', 'whatsapp', 'tiktok'));

-- ── TikTok : créateurs trouvés par Apify (docs/equipe/tiktok.md) ──────────────────────────────────────
-- Un créateur peut n'avoir qu'un compte TikTok : le compte Instagram devient facultatif (l'unicité reste),
-- mais une fiche a toujours au moins l'un des deux comptes. Rejouable sur une base déjà remplie.
ALTER TABLE creators ALTER COLUMN instagram_handle DROP NOT NULL;
ALTER TABLE creators
  ADD COLUMN IF NOT EXISTS tiktok_followers     INTEGER,
  ADD COLUMN IF NOT EXISTS tiktok_engagement    NUMERIC(6,2),   -- % : médiane de (likes + commentaires + partages) / vues
  ADD COLUMN IF NOT EXISTS tiktok_avg_views     INTEGER,        -- vues moyennes des dernières vidéos
  ADD COLUMN IF NOT EXISTS tiktok_videos        INTEGER,        -- nombre de vidéos publiées sur le compte
  ADD COLUMN IF NOT EXISTS tiktok_last_post_at  TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS tiktok_url           TEXT,
  ADD COLUMN IF NOT EXISTS tiktok_posts_semaine NUMERIC(4,1),   -- rythme de publication sur les dernières vidéos
  ADD COLUMN IF NOT EXISTS tiktok_checked_at    TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS source               TEXT NOT NULL DEFAULT 'instagram';   -- instagram | tiktok
UPDATE creators SET tiktok_handle = lower(trim(both '@' from tiktok_handle))
WHERE tiktok_handle IS NOT NULL AND tiktok_handle <> lower(trim(both '@' from tiktok_handle));
UPDATE creators SET tiktok_handle = NULL WHERE tiktok_handle = '';
DO $$ BEGIN
  CREATE UNIQUE INDEX IF NOT EXISTS uq_creators_tiktok ON creators(lower(tiktok_handle)) WHERE tiktok_handle IS NOT NULL;
EXCEPTION WHEN unique_violation THEN
  RAISE NOTICE 'Comptes TikTok en double sur plusieurs fiches : index unique non créé';
END $$;
DO $$ BEGIN
  ALTER TABLE creators ADD CONSTRAINT creators_un_compte CHECK (instagram_handle IS NOT NULL OR tiktok_handle IS NOT NULL);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
CREATE INDEX IF NOT EXISTS idx_creators_source ON creators(source);
-- Comptes TikTok déjà examinés (évite de repayer un profil hors cible)
CREATE TABLE IF NOT EXISTS tiktok_checked (
  handle     TEXT PRIMARY KEY,
  followers  INTEGER,
  verdict    TEXT,
  checked_at TIMESTAMPTZ DEFAULT NOW()
);
-- Consommation Apify par jour (heure de Paris) et par acteur : résultats facturés et coût estimé, pour le plafond journalier
CREATE TABLE IF NOT EXISTS apify_usage (
  day      DATE NOT NULL,
  actor    TEXT NOT NULL,
  runs     INTEGER NOT NULL DEFAULT 0,
  results  INTEGER NOT NULL DEFAULT 0,
  cost_usd NUMERIC(10,4) NOT NULL DEFAULT 0,
  PRIMARY KEY (day, actor)
);

-- Score d'un créateur : la partie « audience » (taille 15, engagement 25, vues 10, activité 15) est calculée avec les
-- chiffres Instagram et avec les chiffres TikTok, et la meilleure des deux est retenue ; le reste est commun
-- (joignable 15, partenariats 10, France 5, niche 5, signaux jusqu'à 10). Un créateur sans TikTok garde son score.
-- TikTok : l'engagement se mesure sur les vues (souvent 5 à 10 %), d'où 2,5 points par point d'engagement (25 à 10 %) ;
-- vues moyennes rapportées aux abonnés (10 si au moins la moitié des abonnés, 5 si au moins 15 %) ;
-- régularité : dernière vidéo récente (10) et rythme de publication (5).
CREATE OR REPLACE FUNCTION creator_score_base(c creators) RETURNS INTEGER LANGUAGE sql STABLE AS $$
  SELECT LEAST(100,
      GREATEST(
        -- Instagram
          CASE WHEN c.followers BETWEEN 5000 AND 100000 THEN 15
               WHEN c.followers BETWEEN 2000 AND 250000 THEN 8 ELSE 0 END
        + LEAST(25, ROUND(COALESCE(c.engagement_rate, 0) * 5))
        + CASE WHEN COALESCE(c.avg_views, 0) >= GREATEST(5000, COALESCE(c.followers, 0) * 0.3) THEN 10
               WHEN COALESCE(c.avg_views, 0) >= 2000 THEN 5 ELSE 0 END
        + CASE WHEN c.dernier_post_at > NOW() - interval '14 days' THEN 10
               WHEN c.dernier_post_at > NOW() - interval '45 days' THEN 5 ELSE 0 END
        + CASE WHEN COALESCE(c.posts_par_semaine, 0) >= 2 THEN 5 WHEN COALESCE(c.posts_par_semaine, 0) >= 1 THEN 2 ELSE 0 END,
        -- TikTok
          CASE WHEN c.tiktok_followers BETWEEN 5000 AND 100000 THEN 15
               WHEN c.tiktok_followers BETWEEN 2000 AND 250000 THEN 8 ELSE 0 END
        + LEAST(25, ROUND(COALESCE(c.tiktok_engagement, 0) * 2.5))
        + CASE WHEN c.tiktok_avg_views IS NULL OR COALESCE(c.tiktok_followers, 0) = 0 THEN 0
               WHEN c.tiktok_avg_views >= GREATEST(5000, c.tiktok_followers * 0.5) THEN 10
               WHEN c.tiktok_avg_views >= GREATEST(1000, c.tiktok_followers * 0.15) THEN 5 ELSE 0 END
        + CASE WHEN c.tiktok_last_post_at > NOW() - interval '14 days' THEN 10
               WHEN c.tiktok_last_post_at > NOW() - interval '45 days' THEN 5 ELSE 0 END
        + CASE WHEN COALESCE(c.tiktok_posts_semaine, 0) >= 2 THEN 5 WHEN COALESCE(c.tiktok_posts_semaine, 0) >= 1 THEN 2 ELSE 0 END)
    + CASE WHEN c.email IS NOT NULL THEN 15
           WHEN c.website IS NOT NULL OR c.liens IS NOT NULL THEN 4 ELSE 0 END
    + CASE WHEN COALESCE(c.partenariats_count, 0) >= 3 THEN 10 WHEN COALESCE(c.partenariats_count, 0) > 0 THEN 6 ELSE 0 END
    + CASE WHEN c.pays = 'FR' THEN 5 ELSE 0 END
    + CASE WHEN c.niche IS NOT NULL THEN 5 ELSE 0 END
    + LEAST(10, 3 * COALESCE(cardinality(c.signaux), 0)))::INTEGER
$$;

-- ── Boîte mail : plusieurs boîtes connectées et tous les emails reçus (docs/equipe/boites-mail.md) ─────────
-- Rejouable sur une base déjà remplie. La configuration unique d'avant (réglage « mail ») devient la première
-- boîte, par défaut ; ce réglage reste ensuite le reflet de la boîte par défaut (lu par l'ancien code).
CREATE TABLE IF NOT EXISTS mail_accounts (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email           TEXT NOT NULL,
  label           TEXT,                              -- nom de la personne ou de la boîte (« Léa », « Équipe »)
  mode            TEXT NOT NULL CHECK (mode IN ('google', 'smtp')),
  config          JSONB NOT NULL DEFAULT '{}',       -- serveurs SMTP / IMAP (rien de secret)
  secret          TEXT,                              -- mot de passe ou jeton Google, chiffré (même format que settings)
  from_name       TEXT NOT NULL DEFAULT 'Fitted',
  signature       TEXT NOT NULL DEFAULT '',
  daily_limit     INTEGER NOT NULL DEFAULT 40,
  active          BOOLEAN NOT NULL DEFAULT TRUE,
  is_default      BOOLEAN NOT NULL DEFAULT FALSE,
  health          JSONB NOT NULL DEFAULT '{}',       -- {state, message, at, paused_until} : comme mail_health, par boîte
  connected_at    TIMESTAMPTZ,
  disconnected_at TIMESTAMPTZ,
  last_poll_at    TIMESTAMPTZ,
  last_poll_error TEXT,
  backfilled_at   TIMESTAMPTZ,                       -- historique de 30 jours déjà relevé
  created_at      TIMESTAMPTZ DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_mail_accounts_email   ON mail_accounts(lower(email));
CREATE UNIQUE INDEX IF NOT EXISTS uq_mail_accounts_default ON mail_accounts((TRUE)) WHERE is_default;
INSERT INTO mail_accounts (email, mode, config, secret, from_name, signature, daily_limit, is_default, connected_at, health)
SELECT lower(s.value->'public'->>'email'), s.value->'public'->>'mode',
       (s.value->'public') - 'mode' - 'email' - 'from_name' - 'signature' - 'daily_limit' - 'connected_at',
       s.value->>'secret', COALESCE(NULLIF(s.value->'public'->>'from_name', ''), 'Fitted'),
       COALESCE(s.value->'public'->>'signature', ''),
       COALESCE(NULLIF(regexp_replace(COALESCE(s.value->'public'->>'daily_limit', ''), '\D', '', 'g'), '')::int, 40),
       NOT EXISTS (SELECT 1 FROM mail_accounts WHERE is_default),
       CASE WHEN s.value->'public'->>'connected_at' ~ '^\d{4}-' THEN (s.value->'public'->>'connected_at')::timestamptz END,
       COALESCE((SELECT h.value->'public' FROM settings h WHERE h.key = 'mail_health'), '{}')
FROM settings s
WHERE s.key = 'mail' AND s.value->'public'->>'mode' IN ('google', 'smtp')
  AND COALESCE(s.value->'public'->>'email', '') <> ''
  AND NOT EXISTS (SELECT 1 FROM mail_accounts a WHERE lower(a.email) = lower(s.value->'public'->>'email'));
-- Boîte d'envoi d'une séquence (vide : la boîte par défaut) et boîte qui a envoyé ou reçu chaque email
ALTER TABLE sequences ADD COLUMN IF NOT EXISTS mail_account_id UUID REFERENCES mail_accounts(id) ON DELETE SET NULL;
ALTER TABLE messages  ADD COLUMN IF NOT EXISTS mail_account_id UUID REFERENCES mail_accounts(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_messages_mail_account ON messages(mail_account_id) WHERE mail_account_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_messages_from_email ON messages(lower(from_email)) WHERE direction = 'outbound';
-- Tous les emails reçus, quel que soit leur type (une ligne par boîte qui l'a reçu)
CREATE TABLE IF NOT EXISTS mailbox (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id   UUID REFERENCES mail_accounts(id) ON DELETE CASCADE,   -- vide : boîte unique d'avant (variables Railway)
  external_id  TEXT NOT NULL,                       -- Message-ID
  thread_ref   TEXT,                                -- fil Gmail
  in_reply_to  TEXT,
  refs         TEXT[] NOT NULL DEFAULT '{}',
  from_email   TEXT,
  from_name    TEXT,
  to_emails    TEXT[] NOT NULL DEFAULT '{}',
  cc_emails    TEXT[] NOT NULL DEFAULT '{}',
  subject      TEXT,
  body         TEXT NOT NULL DEFAULT '',            -- texte nettoyé, limité en taille
  attachments  JSONB NOT NULL DEFAULT '[]',         -- [{name, size, type}] : noms et tailles seulement
  received_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  category     TEXT NOT NULL DEFAULT 'autre'
               CHECK (category IN ('prospect', 'nouveau', 'automatique', 'rejet', 'notification', 'autre')),
  category_manual BOOLEAN NOT NULL DEFAULT FALSE,   -- changée à la main : le robot n'y touche plus
  message_id   UUID REFERENCES messages(id) ON DELETE SET NULL,      -- email rattaché à une conversation
  brand_id     UUID REFERENCES brands(id) ON DELETE SET NULL,
  creator_id   UUID REFERENCES creators(id) ON DELETE SET NULL,
  read_at      TIMESTAMPTZ,
  archived_at  TIMESTAMPTZ,
  created_at   TIMESTAMPTZ DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_mailbox_account_external
  ON mailbox((COALESCE(account_id, '00000000-0000-0000-0000-000000000000'::uuid)), external_id);
CREATE INDEX IF NOT EXISTS idx_mailbox_received ON mailbox(received_at DESC);
CREATE INDEX IF NOT EXISTS idx_mailbox_external ON mailbox(external_id);
CREATE INDEX IF NOT EXISTS idx_mailbox_from     ON mailbox(lower(from_email));
CREATE INDEX IF NOT EXISTS idx_mailbox_brand    ON mailbox(brand_id) WHERE brand_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_mailbox_creator  ON mailbox(creator_id) WHERE creator_id IS NOT NULL;
-- Journal d'erreurs (page « Journal d'erreurs ») : erreurs et avertissements du robot et de l'API, une ligne par
-- empreinte (même catégorie + même message sans chiffres ni identifiants) ; les répétitions incrémentent count.
-- Secrets masqués avant écriture (errorlog.py). Purge : plus de 30 jours (non résolue : 90), 5 000 lignes au plus.
CREATE TABLE IF NOT EXISTS error_log (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  source      TEXT NOT NULL DEFAULT 'robot' CHECK (source IN ('robot', 'api')),
  level       TEXT NOT NULL DEFAULT 'error' CHECK (level IN ('error', 'warning')),
  category    TEXT NOT NULL DEFAULT 'systeme',
  message     TEXT NOT NULL,
  detail      TEXT,                                 -- exception et trace (tronquée)
  context     JSONB NOT NULL DEFAULT '{}',          -- job, séquence, prospect, boîte mail, compte Unipile, route…
  fingerprint TEXT NOT NULL,
  count       INTEGER NOT NULL DEFAULT 1,
  first_seen  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_seen   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  resolved_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_error_log_fingerprint ON error_log(fingerprint);
CREATE INDEX IF NOT EXISTS idx_error_log_last_seen ON error_log(last_seen DESC);
CREATE INDEX IF NOT EXISTS idx_error_log_open ON error_log(last_seen DESC) WHERE resolved_at IS NULL;
ALTER TABLE error_log ADD COLUMN IF NOT EXISTS exc_type TEXT;        -- type d'exception (KeyError, HTTPStatusError…)
ALTER TABLE error_log ADD COLUMN IF NOT EXISTS location TEXT;        -- « outreach/mailer.py:212 · compose »
ALTER TABLE error_log ADD COLUMN IF NOT EXISTS version TEXT;         -- version déployée (commit) à la dernière occurrence
ALTER TABLE error_log ADD COLUMN IF NOT EXISTS first_version TEXT;   -- … et à la première

-- Occurrences détaillées (les 20 dernières par erreur) : contexte du moment, ce que faisait le robot juste avant,
-- réponse du service externe, environnement (service, version, machine)
CREATE TABLE IF NOT EXISTS error_log_events (
  id          BIGSERIAL PRIMARY KEY,
  log_id      UUID NOT NULL REFERENCES error_log(id) ON DELETE CASCADE,
  at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  message     TEXT NOT NULL,
  context     JSONB NOT NULL DEFAULT '{}',
  breadcrumbs JSONB NOT NULL DEFAULT '[]',
  http        JSONB,
  env         JSONB NOT NULL DEFAULT '{}',
  detail      TEXT
);
CREATE INDEX IF NOT EXISTS idx_error_log_events_log ON error_log_events(log_id, at DESC);

-- Occurrences par jour (heure de Paris) : graphique des 14 derniers jours
CREATE TABLE IF NOT EXISTS error_log_days (
  log_id UUID NOT NULL REFERENCES error_log(id) ON DELETE CASCADE,
  day    DATE NOT NULL,
  n      INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (log_id, day)
);
