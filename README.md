# IAQuote 0.4.10

IAQuote est une application locale de préparation de propositions commerciales. La version 0.4.10 ajoute un référentiel automatisé et un centre de diagnostics, sans modifier le comportement fonctionnel de la v0.4.9.

## Nouveautés V0.4.10

- 39 diagnostics déterministes couvrent la classification, la normalisation, les compatibilités, les contraintes commerciales et les prestations ;
- l'écran **Diagnostics** permet de lancer toute la suite ou une seule catégorie, puis d'afficher les résultats et erreurs détaillés avec la version testée ;
- la ligne de commande `python -m app.diagnostics --pretty` exécute le même référentiel ;
- chaque catégorie s'exécute dans un processus enfant limité à une suite prédéfinie ; SQLite et le réseau sont interdits pendant le test, donc aucune écriture de production et aucun appel Ollama ne sont possibles ;
- les 11 défauts présents dans le code v0.4.9 sont figés dans `BASELINE_V049.md` et affichés comme **défauts connus**, jamais comme réussites ;
- une réussite future d'un test historiquement défaillant est signalée comme **corrigée**, tandis qu'un nouvel échec est signalé comme régression ;
- aucune correction fonctionnelle : moteur, règles commerciales, prestations, schéma SQLite, Docker, Ollama et écrans existants restent inchangés.

## Fonctionnalités V0.4.9 conservées

- le budget redevient une **cible non bloquante** : il n'existe plus de plafond à 150 € ; un dépassement est affiché comme avertissement vendeur ;
- lorsque le budget demandé est irréaliste, Qwen3 doit préserver la complétude et la qualité technique minimale, puis proposer la configuration cohérente la moins chère du catalogue ;
- après les tentatives de correction, le dernier résultat exploitable est enregistré et ouvert même s'il reste invalide ; toutes les erreurs non résolues sont conservées sur la fiche vendeur ;
- une proposition principale en erreur reste sélectionnée dans l'historique afin que le vendeur puisse l'examiner, la comparer et lancer une variante ;
- les erreurs de refroidissement CPU déclenchent une résolution déterministe : IAQuote teste les vrais ventirads disponibles et injecte le moins cher qui supprime les incompatibilités bloquantes ;
- une prestation cochée mais absente devient un avertissement visible au lieu de masquer entièrement la proposition ;
- le journal de génération conserve les erreurs de validation même lorsque le traitement se termine avec un résultat consultable ;
- aucune migration SQLite : schéma 9, volume, identifiants et données enrichies restent inchangés.

## Correction V0.4.8.1 conservée

- **Montage PC** préfère explicitement la référence `106002` ;
- **Mise à jour BIOS** préfère explicitement la référence `S1960012` ;
- **Installation Windows** préfère explicitement la référence `C03E0001` ;
- la désignation réelle « Mise à jour du BIOS / UEFI » est reconnue sans dépendre d'une formulation exacte ;
- la reconnaissance historique par catégorie et désignation reste disponible en repli pour les autres catalogues ;
- le budget réservé et la ligne injectée dans le devis utilisent la même référence.

## Fonctionnalités V0.4.8 conservées

- quatre cases explicites pilotent **Montage PC**, **Mise à jour BIOS**, **Installation Windows** et **Licence Windows** ; elles sont indépendantes et la licence reste décochée par défaut ;
- les prestations cochées sont ajoutées par IAQuote, jamais choisies ou supprimées par Qwen3 ; une prestation absente est maintenant signalée sur la proposition consultable ;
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
- budget cible prioritaire mais non bloquant ; tout dépassement est chiffré et présenté au vendeur ;
- préférence NVIDIA légère pour le jeu, jamais transformée en interdiction d'une meilleure solution AMD ;
- validation sur les fiches complètes conservées dans SQLite : stock, fonctions requises, marque, budget et compatibilités ;
- corrections ciblées : Qwen3 conserve les choix valides et remplace seulement les composants responsables ;
- le dernier résultat structuré exploitable est conservé après les corrections, avec un état honnête ; une indisponibilité Ollama avant toute réponse exploitable reste un échec explicite.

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
GENERATION_BUDGET_TOLERANCE=150  # conservée pour compatibilité, non bloquante depuis V0.4.9
GENERATION_KNOWLEDGE_CHARS=120
```

Les limites peuvent être ajustées sans modifier la base. Augmenter le nombre de candidats ou la longueur des notes augmente directement le contexte envoyé à Qwen3.

## Déploiement

1. Sauvegarder le volume `iaquote_iaquote_data`.
2. Publier le contenu de cette archive à la racine du dépôt.
3. Attendre la réussite de la CI et la publication de `ghcr.io/siivolabs/iaquote:latest` et `ghcr.io/siivolabs/iaquote:0.4.10`.
4. Dans Dockge : **Pull**, puis **Recreate/Deploy**.
5. Ne pas supprimer le volume et ne pas modifier ses permissions.
6. Vérifier : `curl -sS http://127.0.0.1:8094/api/health`.

Réponse attendue : `{"database":"ok","status":"ok","version":"0.4.10"}`.

## Développement

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest
python -m app.diagnostics --pretty
flask --app 'app:create_app' run --host 0.0.0.0 --port 8094
```
