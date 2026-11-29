# IAQuote 0.4.4

IAQuote est une application locale de préparation de propositions commerciales. La version 0.4.4 conserve le moteur compact de la V0.4.3 et ajoute trois contrôles métier ciblés : alternatives réellement différentes, cohérence commerciale des PC gaming et dimensionnement de l'alimentation selon la consommation.

## Corrections V0.4.4

- une variante AMD/Intel impose réellement la marque demandée, même si la demande source mentionne l'autre marque ;
- le processeur et la plateforme sont comparés à la proposition source ; une variante identique est corrigée puis refusée si elle reste inchangée ;
- la génération d'une variante est suivie depuis la page vendeur et son résultat validé s'ouvre automatiquement ;
- un PC gaming neuf utilise au minimum un Ryzen 5/Core 5 et écarte les chipsets d'entrée de gamme identifiables ;
- un SSD NVMe est le choix par défaut, sauf demande explicite de SATA, réparation ou réemploi ;
- l'alimentation est contrôlée à partir de la consommation CPU/GPU, de 50 W pour le reste du système et d'une réserve de 30 % pour les pics ;
- une alimentation insuffisante est refusée et un surdimensionnement injustifié est corrigé lorsqu'une référence suffisante et moins chère existe.

## Moteur de devis compact

- compréhension déterministe des usages, du budget, de la marque et des fonctions indispensables ;
- présélection diversifiée par famille (pertinence, disponibilité, prix bas et proximité de l'enveloppe) ;
- 60 candidats au maximum par défaut, au lieu de transmettre toutes les fiches détaillées ;
- caractéristiques limitées aux données utiles à la décision et notes métier tronquées de façon sûre ;
- budget cible prioritaire, avec une tolérance commerciale configurable de 150 € qui exige une justification précise ;
- préférence NVIDIA légère pour le jeu, jamais transformée en interdiction d'une meilleure solution AMD ;
- validation sur les fiches complètes conservées dans SQLite : stock, fonctions requises, marque, budget et compatibilités ;
- corrections ciblées : Qwen3 conserve les choix valides et remplace seulement les composants responsables ;
- aucun fallback commercial : une réponse invalide ou une indisponibilité Ollama n'enregistre aucune proposition.

## Mesures et diagnostic

Chaque génération conserve dans `generation_runs_v4` :

- le nombre de candidats et de tentatives ;
- la taille cumulée des prompts en caractères ;
- les tokens d'entrée et de sortie réellement rapportés par Ollama ;
- le nombre d'appels au modèle, la durée et la raison d'échec.

Ces quatre compteurs sont ajoutés par la migration additive de schéma 8 : `prompt_chars`, `prompt_tokens`, `completion_tokens` et `model_calls`.

## Compatibilité

- `DATABASE_PATH=/data/devisia.sqlite`, utilisateur Docker `10001:0` et volume `iaquote_iaquote_data` inchangés ;
- données, identifiants et séquences SQLite historiques conservés ;
- schéma V0.4 historique (`client_name`, `constraints_text`, propositions liées à la demande) et schéma compact pris en charge ;
- aucune base SQLite incluse dans le dépôt ou l'archive ;
- migration additive et idempotente vers le schéma 8.

## Variables de génération

```text
OLLAMA_TIMEOUT_SECONDS=180
OLLAMA_CORRECTION_ATTEMPTS=2
GENERATION_CANDIDATES_PER_ROLE=6
GENERATION_MAX_CANDIDATES=60
GENERATION_BUDGET_TOLERANCE=150
GENERATION_KNOWLEDGE_CHARS=120
```

Les limites peuvent être ajustées sans modifier la base. Augmenter le nombre de candidats ou la longueur des notes augmente directement le contexte envoyé à Qwen3.

## Déploiement

1. Sauvegarder le volume `iaquote_iaquote_data`.
2. Publier le contenu de cette archive à la racine du dépôt.
3. Attendre la réussite de la CI et la publication de `ghcr.io/siivolabs/iaquote:latest` et `ghcr.io/siivolabs/iaquote:0.4.4`.
4. Dans Dockge : **Pull**, puis **Recreate/Deploy**.
5. Ne pas supprimer le volume et ne pas modifier ses permissions.
6. Vérifier : `curl -sS http://127.0.0.1:8094/api/health`.

Réponse attendue : `{"database":"ok","status":"ok","version":"0.4.4"}`.

## Développement

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest
flask --app 'app:create_app' run --host 0.0.0.0 --port 8094
```
