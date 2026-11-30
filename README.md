# IAQuote 0.4.8.1

IAQuote est une application locale de préparation de propositions commerciales. La version 0.4.8.1 corrige la correspondance entre les cases de prestations et les références réelles du catalogue, tout en conservant toutes les protections et fonctions de la V0.4.8.

## Correction V0.4.8.1

- **Montage PC** préfère explicitement la référence `106002` ;
- **Mise à jour BIOS** préfère explicitement la référence `S1960012` ;
- **Installation Windows** préfère explicitement la référence `C03E0001` ;
- la désignation réelle « Mise à jour du BIOS / UEFI » est reconnue sans dépendre d'une formulation exacte ;
- la reconnaissance historique par catégorie et désignation reste disponible en repli pour les autres catalogues ;
- le budget réservé et la ligne injectée dans le devis utilisent la même référence.

## Fonctionnalités V0.4.8 conservées

- quatre cases explicites pilotent **Montage PC**, **Mise à jour BIOS**, **Installation Windows** et **Licence Windows** ; elles sont indépendantes et la licence reste décochée par défaut ;
- les prestations cochées sont ajoutées par IAQuote, jamais choisies ou supprimées par Qwen3 ; une prestation cochée absente du catalogue interrompt la génération avec un message explicite ;
- leur coût est réservé avant l'arbitrage matériel et les variantes reprennent exactement les choix de la proposition source ;
- une couche de normalisation en lecture seule interprète les libellés enrichis français et hétérogènes sans modifier `technical_json` ; `manual_technical_json` reste prioritaire ;
- `Support du processeur`, `Contrôleur mémoire`, `Format de mémoire`, `Ventilateur fourni`, `NVMe`, `Consommation`, `Longueur` et `Epaisseur` alimentent désormais les champs canoniques du validateur ;
- `NVMe: Non` est reconnu comme une valeur négative : la présence du mot NVMe ne peut plus faire passer un SSD SATA pour un NVMe ;
- sockets, DDR4/DDR5, DIMM/SO-DIMM, refroidisseur fourni, consommation et dimensions sont contrôlés à partir des valeurs normalisées ;
- aucune donnée catalogue n'est réécrite, aucune migration de schéma n'est ajoutée et les demandes antérieures sans cases explicites conservent leur comportement historique.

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
- schéma 9 inchangé et initialisation idempotente ; aucune table historique n'est reconstruite.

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
3. Attendre la réussite de la CI et la publication de `ghcr.io/siivolabs/iaquote:latest` et `ghcr.io/siivolabs/iaquote:0.4.8.1`.
4. Dans Dockge : **Pull**, puis **Recreate/Deploy**.
5. Ne pas supprimer le volume et ne pas modifier ses permissions.
6. Vérifier : `curl -sS http://127.0.0.1:8094/api/health`.

Réponse attendue : `{"database":"ok","status":"ok","version":"0.4.8.1"}`.

## Développement

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest
flask --app 'app:create_app' run --host 0.0.0.0 --port 8094
```
