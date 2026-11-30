# IAQuote 0.4.7

IAQuote est une application locale de préparation de propositions commerciales. La version 0.4.7 fiabilise l'écriture dans les catalogues SQLite historiques et rend déterministes les contrôles techniques, l'intégration des prestations et l'arbitrage du budget gaming. Toutes les protections et fonctions de la V0.4.6 sont conservées.

## Correction V0.4.7

- les créations d'articles inspectent le schéma `products` existant et renseignent `imported_at` lorsqu'il est obligatoire ; les modifications le préservent ;
- les écritures hardware, software, service et pack conservent un coût inconnu à `NULL`, valident le JSON, refusent les références en double et ne renvoient plus de page 500 brute pour une erreur SQLite attendue ;
- sockets et générations CPU, DDR4/DDR5, DIMM/SO-DIMM, refroidissement, dimensions GPU/boîtier, puissance et connectique PSU sont contrôlés avant l'enregistrement d'une proposition ;
- le NVMe reste obligatoire par défaut, hors exception SATA, réparation ou réemploi explicitement demandée ;
- le coût complet de la plateforme CPU/carte mère/RAM/refroidissement est comparé au GPU après réservation des prestations ;
- montage, mise à jour BIOS, installation système et licence Windows ont des rôles distincts et sont budgétés selon la demande ;
- les alternatives préservent les prestations de la source et ne peuvent pas effondrer les performances graphiques ;
- l'état vendeur distingue **Validée**, **À vérifier**, **Invalide** et **Corrigée** après revalidation complète ;
- aucune donnée catalogue ne doit être réimportée ou réenrichie.

## Protections conservées des V0.4.5 et V0.4.6

- la présélection et la validation distinguent désormais DIMM et SO-DIMM ; un module portable est refusé pour une tour de bureau ;
- les ventilateurs de boîtier forment une famille séparée et ne peuvent plus être présentés comme refroidissement CPU ;
- les variantes gaming refusent une baisse majeure et mesurable du GPU, notamment RTX 3050 vers GT 1030 ; les modèles inconnus déclenchent une vérification vendeur ;
- le choix du boîtier intègre l'usage : économie et fonctionnalité en bureautique, airflow et finition en gaming ; un surcoût bureautique important doit être justifié ;
- le calcul électrique lit aussi les caractéristiques imbriquées et les alias français/anglais, puis reconnaît la puissance d'une alimentation dans sa désignation, par exemple `TX650+` ;
- l'état affiché distingue **Validée**, **À vérifier** et **Invalide** au lieu de déclarer validée une proposition dont des données critiques manquent ;
- la progression décrit les opérations réellement exécutées et un volet affiche les événements techniques, métriques et corrections en temps réel ;
- les règles V0.4.4 restent actives : plateforme gaming cohérente, NVMe par défaut, alternatives réelles et dimensionnement de l'alimentation.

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

Le schéma 9 ajoute uniquement `generation_events_v4`. Chaque événement contient l'étape, la progression, le niveau, un message lisible, des détails techniques JSON et son horodatage. Les quatre compteurs Ollama restent dans `generation_runs_v4`.

## Compatibilité

- `DATABASE_PATH=/data/devisia.sqlite`, utilisateur Docker `10001:0` et volume `iaquote_iaquote_data` inchangés ;
- données, identifiants et séquences SQLite historiques conservés ;
- schéma V0.4 historique (`client_name`, `constraints_text`, propositions liées à la demande) et schéma compact pris en charge ;
- aucune base SQLite incluse dans le dépôt ou l'archive ;
- migration additive et idempotente vers le schéma 9 ; aucune table historique n'est reconstruite.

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
3. Attendre la réussite de la CI et la publication de `ghcr.io/siivolabs/iaquote:latest` et `ghcr.io/siivolabs/iaquote:0.4.7`.
4. Dans Dockge : **Pull**, puis **Recreate/Deploy**.
5. Ne pas supprimer le volume et ne pas modifier ses permissions.
6. Vérifier : `curl -sS http://127.0.0.1:8094/api/health`.

Réponse attendue : `{"database":"ok","status":"ok","version":"0.4.7"}`.

## Développement

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest
flask --app 'app:create_app' run --host 0.0.0.0 --port 8094
```
