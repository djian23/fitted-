# IA gratuites hors OpenRouter : quels fournisseurs brancher

*Relevé du 4 décembre 2026. Les paliers gratuits changent souvent (plusieurs ont disparu en 2026) : revérifier avant de compter dessus.*

**Pourquoi.** Le quota gratuit d'OpenRouter vaut pour tout le compte : 50 requêtes par jour, ou 1 000 après un achat unique de 10 $ de crédits. Faire tourner ses modèles ne donne aucune requête de plus. Chaque fournisseur ci-dessous a en revanche **son propre** quota : `worker/llm.py` les enchaîne et additionne leurs paliers gratuits.

**Unité utilisée.** Une « requête » = une question de `enrichment/ai.py`, soit 5 fiches. Elle consomme environ 2 000 à 2 500 tokens (entrée et sortie). Quand le fournisseur limite en tokens par jour, le budget ci-dessous en tient compte.

## 1. Tableau comparatif

| Fournisseur | URL compatible OpenAI | Liste des modèles | Modèles gratuits utiles (français, JSON) | Limites du palier gratuit | Carte bancaire | Entraînement sur les prompts | Hébergement | Budget dans Fitted |
|---|---|---|---|---|---|---|---|---|
| **Groq** | `https://api.groq.com/openai/v1` | `GET /models` (clé) | `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-20b` | Par modèle : 30 req/min, 1 000 req/jour, 8 000 tokens/min, **200 000 tokens/jour**. Llama 3.3 70B est passé en offre Enterprise. | Non | Non : les données client ne servent pas à l'entraînement ; conservation 30 jours au plus, désactivable (ZDR) | États-Unis | 240 / jour (≈ 80 par modèle, borné par les tokens) |
| **Google Gemini** (AI Studio) | `https://generativelanguage.googleapis.com/v1beta/openai` | `GET /models` (clé) | `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3.8-flash`, `gemini-2.5-flash`, `gemma-4-31b-it` | Par projet et par modèle, affiché seulement dans AI Studio. Les sources tierces vont de 20 à 1 500 req/jour selon le modèle. Remise à zéro à minuit, heure du Pacifique. | Non (compte Google) | **Hors UE : oui** (relecture humaine possible). **Compte situé dans l'EEE, en Suisse ou au Royaume-Uni : non**, les conditions « payantes » s'appliquent aussi au gratuit | Google (États-Unis, UE) | 250 / jour (prudent) |
| **Cloudflare Workers AI** | `https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/v1` | `/accounts/{id}/ai/models/search` (format non OpenAI) : liste fixe | `@cf/google/gemma-4-26b-a4b-it`, `@cf/openai/gpt-oss-120b`, `@cf/mistralai/mistral-small-3.1-24b-instruct`, `@cf/meta/llama-3.3-70b-instruct-fp8-fast` | **10 000 « neurons » par jour** pour le compte, remise à zéro à 00:00 UTC. Une analyse coûte ≈ 33 neurons avec Gemma 4 26B, ≈ 100 avec gpt-oss-120b, ≈ 180 avec Llama 3.3 70B. | Non | Non : Cloudflare n'entraîne pas sur le contenu client de Workers AI | Réseau mondial Cloudflare | 150 / jour |
| **OVHcloud AI Endpoints** | `https://oai.endpoints.kepler.ai.cloud.ovh.net/v1` | `GET /models` (sans clé) | `Mistral-Small-3.2-24B-Instruct-2506`, `Meta-Llama-3_3-70B-Instruct`, `gpt-oss-120b`, `Qwen3.6-27B`, `DeepSeek-V4.1-Flash-1017`, `gemma-4-26b-a4b` | **Accès anonyme, sans clé** : 2 req/min par adresse IP et par modèle. Avec une clé : 400 req/min, mais facturé (une clé de projet sans moyen de paiement ne marche pas). | Non (anonyme) | Non : « les données ne sont ni stockées ni partagées » | **France (UE)** | 200 / jour (anonyme) |
| **SambaNova** | `https://api.sambanova.ai/v1` | `GET /models` (liste aussi les modèles payants) : liste fixe | `gpt-oss-120b`, `gemma-4-31B-it` | Palier gratuit (aucun moyen de paiement lié) : **20 req/jour et par modèle**, 20 req/min, 200 000 tokens/jour | Non (en ajouter une fait passer au palier payant) | Non selon SambaNova (prompts ni stockés ni utilisés) ; pas de durée de conservation publiée | États-Unis | 40 / jour |
| **NVIDIA NIM** (build.nvidia.com) | `https://integrate.api.nvidia.com/v1` | `GET /models` (sans clé) | `nvidia/nemotron-3.5-lightning-30b-a3b`, `mistralai/mistral-large-4-1t-a52b`, `z-ai/glm-5.3-flash`, `moonshotai/kimi-k3.1-pro` | 40 req/min, pas de quota du jour publié. **Conditions d'essai** : prévu pour l'évaluation, pas la production. | Non (vérification par téléphone) | **Possible** : les conditions d'essai (§ 3.3) autorisent NVIDIA à utiliser les échanges pour améliorer ses produits ; lectures divergentes | États-Unis | 300 / jour, en secours |
| **Z.ai** (Zhipu, GLM) | `https://api.z.ai/api/paas/v4` | `GET /models` (clé) | `glm-4.7-flash`, `glm-4.5-flash` (retrait annoncé) | Modèles « Flash » gratuits ; limites non publiées (≈ 1 requête à la fois, ≈ 1 000/jour selon des sources tierces) | Non | **Non documenté** : traité comme « peut entraîner » | Singapour / Chine | 200 / jour, en secours |
| **OpenRouter** (déjà branché) | `https://openrouter.ai/api/v1` | `GET /models` (sans clé) | `google/gemma-4-31b-it:free`, `nvidia/nemotron-3.5-lightning:free`… | 20 req/min, **50 req/jour pour tout le compte** (1 000 après 10 $ de crédits achetés une fois) | Non | **Selon le modèle** : beaucoup d'endpoints gratuits exigent d'accepter l'entraînement | Selon le modèle | 45 / jour, en secours |

### Écartés ou seulement des crédits ponctuels

| Fournisseur | Situation en décembre 2026 |
|---|---|
| Cerebras | Palier gratuit ouvert supprimé le 21 juillet 2026 : crédit unique de 5 $ valable 30 jours, carte bancaire exigée. **Crédit ponctuel.** |
| Mistral (La Plateforme) | Le plan « Experiment » a disparu ; le mode Free ne comprend plus d'accès API (requêtes refusées en 402), les 10 $/mois de crédits ont été retirés le 7 octobre 2026. Le gratuit entraînait sur les données (désactivable). **Écarté**, à revoir si Mistral rouvre un accès. |
| GitHub Models | **Fermé le 30 juillet 2026.** |
| Hugging Face Inference Providers | Plus de crédits mensuels pour les comptes gratuits (2 $/mois seulement avec PRO, payant). **Écarté.** |
| Cohere (clé d'essai) | 1 000 appels par mois, 20 req/min, mais **interdite en usage commercial ou en production** : inutilisable pour un CRM de prospection. |
| Chutes | Palier gratuit terminé en mars 2026 (offres payantes à partir de 3 $/mois). |
| Together, Fireworks, DeepInfra, Nebius, Novita, Hyperbolic, DeepSeek… | Crédits d'inscription uniques (de 1 $ à quelques millions de tokens), pas de palier durable. **Crédits ponctuels.** |
| Scaleway Generative APIs | 1 000 000 de tokens offerts aux nouveaux clients (compte avec moyen de paiement), puis payant. **Crédit ponctuel**, même si l'hébergement en France est un atout. |
| Ollama Cloud, Kluster, Featherless, Puter… | Gratuit supprimé ou service arrêté en 2026. |
| Agrégateurs sans clé (Pollinations, DuckDuckGo, etc.) | Pas de conditions d'utilisation claires pour un usage automatisé : écartés. |

## 2. Recommandations

À brancher en priorité, dans cet ordre (c'est l'ordre par défaut de `worker/llm.py`) :

1. **Groq** : modèles gpt-oss et Qwen rapides, bons en JSON, sans entraînement. ≈ 240 analyses par jour.
2. **Google Gemini** : modèles Flash très bons en français. Gratuit sans entraînement **pour un compte situé dans l'UE** : créer la clé depuis le compte Google de Fitted, en France. ≈ 250 par jour (prudent, à ajuster selon AI Studio).
3. **Cloudflare Workers AI** : 10 000 neurons par jour, sans entraînement. Demande l'identifiant de compte en plus du jeton. ≈ 150 par jour.
4. **OVHcloud AI Endpoints** : français, hébergé en France, **sans clé**. Limité à 2 requêtes par minute et par modèle, et partagé par adresse IP : sur Railway, l'adresse de sortie peut être commune à d'autres clients, d'où des 429 plus fréquents (le robot passe alors au suivant). ≈ 200 par jour.
5. **SambaNova** : petit appoint (40 par jour), sans carte.

Ensuite, seulement en secours (ils passent toujours en dernier et peuvent être exclus d'un clic) : **NVIDIA NIM**, **Z.ai**, **OpenRouter**.

**Total possible.** Avec les 5 recommandés et OpenRouter : ≈ **925 requêtes par jour**, soit ≈ 4 600 fiches. Avec NVIDIA et Z.ai en plus : ≈ **1 425 requêtes par jour**. Le cadencement actuel de l'analyse (30 fiches toutes les 20 min, soit 6 requêtes) en consomme au plus ≈ 430 par jour : 2 ou 3 fournisseurs suffisent déjà, les autres servent de relais quand un quota est atteint.

**Données.** `enrichment/ai.py` n'envoie que des informations publiques nettoyées (bio sans email, téléphone ni lien ; jamais l'email, le téléphone ou les échanges). Même ainsi, un nom ou un pseudo Instagram reste une donnée personnelle au sens du RGPD : préférer les fournisseurs sans entraînement, et cocher « N'utiliser que les services qui n'entraînent pas… » dans Réglages si l'on veut une règle stricte.

## 3. Ce qui est implémenté

- `worker/llm.py` : registre `PROVIDERS` (adresse, clé, modèles par défaut, découverte des modèles, limites, politique sur les données, heure de remise à zéro, portée du quota du jour). Rotation **entre fournisseurs puis entre modèles**, 3 essais au plus par fournisseur et 8 par question. Budget du jour et pauses propres à chaque fournisseur. 429 « par minute » → pause du modèle (durée `Retry-After` si fournie) ; quota du jour → modèle (Groq, Gemini, SambaNova) ou fournisseur entier (OpenRouter, Cloudflare) en pause jusqu'à la remise à zéro ; 401 → fournisseur en pause 1 h ; 404 → modèle écarté 24 h ; réponse illisible → 30 min.
- Réglages (`settings.llm_prefs`, modifiables dans Réglages › Outils de recherche › IA gratuites ou par `PUT /api/settings/llm`) : ordre d'essai, exclusion des fournisseurs qui entraînent, accès sans clé (OVHcloud), budgets par fournisseur. Variables d'environnement : `LLM_BUDGET_GROQ`, `LLM_BUDGET_GEMINI`… ; `LLM_DAILY_REQUESTS` reste le budget d'OpenRouter.
- Clés : `groq_api_key`, `gemini_api_key`, `cloudflare_api_token` + `cloudflare_account_id`, `sambanova_api_key`, `nvidia_api_key`, `zai_api_key`, `openrouter_api_key`, chiffrées comme les autres (ou en variables Railway du même nom en majuscules).
- `settings.llm_state` garde l'état par fournisseur (`providers`) et les totaux à la racine ; l'ancien format (OpenRouter seul) est repris automatiquement.

## 4. Sources

- OpenRouter, limites des modèles gratuits : https://openrouter.ai/docs/api-reference/limits ; comparatif 2026 : https://openrouter.ai/blog/tutorials/free-llm-apis-compared/
- Groq, limites : https://console.groq.com/docs/rate-limits ; modèles : https://console.groq.com/docs/models ; données : https://console.groq.com/docs/your-data ; relevé tiers du 30/11/2026 : https://benchlm.ai/md/free-tier/groq.md
- Gemini, conditions (exception EEE, Suisse, Royaume-Uni) : https://aistudio.google.com/docs/terms ; limites : https://aistudio.google.com/docs/rate-limits ; liste des modèles gratuits (relevé tiers du 03/12/2026) : https://freellm.net/providers/google-gemini
- Cloudflare Workers AI, tarifs et 10 000 neurons/jour : https://developers.cloudflare.com/workers-ai/platform/pricing/ ; confidentialité : https://developers.cloudflare.com/workers-ai/privacy/
- OVHcloud AI Endpoints, limites et données : https://docs.ovhcloud.com/en/guides/public-cloud/ai-machine-learning/ai-endpoints-capabilities ; démarrage : https://docs.ovhcloud.com/fr/guides/public-cloud/ai-machine-learning/ai-endpoints-getting-started
- SambaNova, limites du palier gratuit : https://docs.sambanova.ai/docs/en/models/rate-limits ; données : https://community.sambanova.ai/t/data-handling-and-retention/1314
- NVIDIA NIM, 40 req/min et conditions d'essai : https://forums.developer.nvidia.com/t/is-nim-free/369368 , https://forums.developer.nvidia.com/t/api-trial/385386
- Z.ai, modèles Flash gratuits (sources tierces) : https://freellm.net/providers/z-ai-zhipu-ai , https://www.developersdigest.tech/models/free-api/zai
- Cerebras, fin du gratuit : https://www.cerebras.ai/pricing , https://inference-docs.cerebras.ai/support/rate-limits
- Mistral, fin de l'accès API gratuit : https://docs.mistral.ai/deployment/laplateforme/tier/ , https://www.aifreeapi.com/en/posts/mistral-api-free-tier
- GitHub Models, fermeture : https://docs.github.com/en/github-models/use-github-models/prototyping-with-ai-models
- Hugging Face, crédits : https://huggingface.co/docs/inference-providers/pricing
- Cohere, clé d'essai : https://docs.cohere.com/docs/rate-limits , https://cohere.com/pricing
- Scaleway, 1 M de tokens offerts : https://www.scaleway.com/en/docs/generative-apis/faq/
- Suivi communautaire des paliers gratuits (mis à jour le 24/11/2026) : https://raw.githubusercontent.com/diegosouzapw/OmniRoute/HEAD/docs/reference/FREE_TIERS.md

Vérifications faites le 4/12/2026 depuis le serveur de dev : `GET /models` répond sans clé chez OVHcloud, NVIDIA, SambaNova et OpenRouter (les identifiants de modèles ci-dessus en viennent) ; Groq et Z.ai demandent une clé. Un appel anonyme à OVHcloud a renvoyé « API rate limit exceeded » : l'adresse IP de sortie était déjà partagée, ce qui confirme la réserve du point 4.
