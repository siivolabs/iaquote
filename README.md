# IAQuote 0.4.11.4

IAQuote est une application locale de préparation de propositions commerciales. La version 0.4.11.4 sépare l'identification commerciale universelle, la qualification technique et la compatibilité des devis.

## Correction V0.4.11.4

- un référentiel indépendant du moteur de devis couvre les 75 catégories non vides observées dans le catalogue importé ;
- la catégorie CSV identifie d'abord le produit, la désignation ne servant qu'aux catégories vides, futures ou ambiguës ;
- les articles hors assemblage PC deviennent `identified` sans fausse exigence technique ;
- seules les familles disposant d'un contrôle utile peuvent devenir `qualified` ou `needs_review` ;
- le stockage amovible et externe reste distinct du stockage interne et n'est pas proposé comme disque système ;
- les états historiques `insufficient` et `not_applicable` sont remplacés lors d'une requalification complète ;
- le schéma 12 ajoute trois colonnes d'identification sur `products` et un compteur de lot, sans réécrire les données ;
- le référentiel contient désormais 51 diagnostics déterministes.

## Correction V0.4.11.3 conservée

- distinction de la RAM, du stockage interne, amovible et externe ;
- distinction des alimentations complètes et accessoires d'alimentation ;
- suppression des champs canoniques automatiques hors contexte sans réécriture des JSON source.

## Correction V0.4.11.2

- les cartes microSD/SDHC/SDXC classées dans la catégorie générique « Mémoire » sont reconnues comme stockage, jamais comme RAM ;
- une configuration gaming neuve doit contenir au moins 16 Go de RAM au total ; deux modules de 8 Go restent valides ;
- les références de 16 Go et plus sont favorisées dans la présélection gaming, sans masquer les modules de 8 Go utilisables par paire ;
- la hauteur du Fox Spirit GT120 est extraite depuis la valeur enrichie `Dimensions: Hauteur (ventilateur inclus) 150 mm` ;
- lors d'une correction, seules les familles responsables des erreurs déterministes peuvent changer ; par exemple, une alimentation insuffisante ne peut plus remplacer la RAM ;
- chaque tentative journalise les références proposées par Qwen3, les références effectivement conservées, les rôles modifiables et les ajouts/suppressions ;
- aucune réponse complète ni raisonnement interne du modèle n'est conservé ;
- le référentiel contenait alors 43 diagnostics déterministes.

## Correction V0.4.11.1 conservée

- le moteur ne signale plus systématiquement une capacité thermique inconnue lorsque le ventirad ne publie aucun indice comparable ;
- une capacité ou recommandation constructeur explicite reste contrôlée et peut toujours produire une incompatibilité bloquante ;
- le socket et l'encombrement restent les contrôles mécaniques prioritaires ;
- Qwen3 arbitre ensuite selon le processeur, l'usage, le silence recherché et le budget, sans inventer de puissance de dissipation ;
- la réparation déterministe préfère un refroidisseur dont la compatibilité physique est documentée avant de comparer les prix ;
- le contrôle dédié à la politique thermique reste actif.

## Nouveautés V0.4.11 conservées

- les 11 défauts historiques du référentiel v0.4.9 passent à l'état **corrigé** ;
- le catalogue conserve séparément le JSON enrichi original, les corrections manuelles prioritaires et le JSON normalisé ;
- chaque article reçoit un état `identified`, `qualified`, `needs_review` ou `error` (les anciens états restent lisibles jusqu’à requalification), une confiance, une liste d'anomalies, une empreinte de source et une date de traitement ;
- **Administration → Qualification du catalogue** traite les articles existants sans accès Internet et présente les contrôles à effectuer ;
- la même qualification est rejouée après une modification vendeur ou un nouvel enrichissement ;
- l'enrichissement dispose à nouveau d'un bouton de lancement et reste fail-closed : une requête JSON à la fois, hôtes autorisés, arrêt sur refus réseau ;
- la navigation principale contient uniquement **Nouveau devis** et **Catalogue** ; les fonctions secondaires sont regroupées sous **Administration** ;
- les diagnostics sont exportables en JSON ou CSV ;
- les migrations vers les schémas 10, 11 et 12 sont strictement additives et ne modifient ni les identifiants ni le volume Docker.

## Référentiel de diagnostics conservé de V0.4.10

- 51 diagnostics déterministes couvrent la classification, la normalisation, les compatibilités, les contraintes commerciales et les prestations ;
- l'écran **Diagnostics** permet de lancer toute la suite ou une seule catégorie, puis d'afficher les résultats et erreurs détaillés avec la version testée ;
- la ligne de commande `python -m app.diagnostics --pretty` exécute le même référentiel ;
- chaque catégorie s'exécute dans un processus enfant limité à une suite prédéfinie ; SQLite et le réseau sont interdits pendant le test, donc aucune écriture de production et aucun appel Ollama ne sont possibles ;
- les 11 défauts présents dans le code v0.4.9 restent figés dans `BASELINE_V049.md` et sont désormais affichés comme **corrigés** ;
- un nouvel échec reste signalé comme régression ;
- SQLite et le réseau restent interdits dans les processus de diagnostic.

## Fonctionnalités V0.4.9 conservées

- le budget redevient une **cible non bloquante** : il n'existe plus de plafond à 150 € ; un dépassement est affiché comme avertissement vendeur ;
- lorsque le budget demandé est irréaliste, Qwen3 doit préserver la complétude et la qualité technique minimale, puis proposer la configuration cohérente la moins chère du catalogue ;
- après les tentatives de correction, le dernier résultat exploitable est enregistré et ouvert même s'il reste invalide ; toutes les erreurs non résolues sont conservées sur la fiche vendeur ;
- une proposition principale en erreur reste sélectionnée dans l'historique afin que le vendeur puisse l'examiner, la comparer et lancer une variante ;
- les erreurs de refroidissement CPU déclenchent une résolution déterministe : IAQuote teste les vrais ventirads disponibles, privilégie la compatibilité physique documentée, puis le prix ;
- une prestation cochée mais absente devient un avertissement visible au lieu de masquer entièrement la proposition ;
- le journal de génération conserve les erreurs de validation même lorsque le traitement se termine avec un résultat consultable ;
- le moteur de devis V0.4.9 reste inchangé ; le schéma 10 ajoute uniquement la qualification du catalogue.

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
- corrections ciblées : IAQuote verrouille désormais les composants non responsables avant de valider la réponse corrigée de Qwen3 ;
- le dernier résultat structuré exploitable est conservé après les corrections, avec un état honnête ; une indisponibilité Ollama avant toute réponse exploitable reste un échec explicite.

## Mesures et diagnostic

Chaque génération conserve dans `generation_runs_v4` :

- le nombre de candidats et de tentatives ;
- la taille cumulée des prompts en caractères ;
- les tokens d'entrée et de sortie réellement rapportés par Ollama ;
- le nombre d'appels au modèle, la durée et la raison d'échec.

Le schéma 9 ajoute uniquement `generation_events_v4`. Chaque événement contient l'étape, la progression, le niveau, un message lisible, des détails techniques JSON et son horodatage. Depuis la V0.4.11.2, ces détails existants enregistrent aussi les références avant/après correction et les rôles autorisés. Les quatre compteurs Ollama restent dans `generation_runs_v4`.

## Compatibilité

- `DATABASE_PATH=/data/devisia.sqlite`, utilisateur Docker `10001:0` et volume `iaquote_iaquote_data` inchangés ;
- données, identifiants et séquences SQLite historiques conservés ;
- schéma V0.4 historique (`client_name`, `constraints_text`, propositions liées à la demande) et schéma compact pris en charge ;
- aucune base SQLite incluse dans le dépôt ou l'archive ;
- schéma 12 additif et initialisation idempotente ; aucune table historique n'est reconstruite.

## Variables de génération

```text
OLLAMA_TIMEOUT_SECONDS=180
OLLAMA_CORRECTION_ATTEMPTS=2
GENERATION_CANDIDATES_PER_ROLE=6
GENERATION_MAX_CANDIDATES=60
GENERATION_BUDGET_TOLERANCE=150  # conservée pour compatibilité, non bloquante depuis V0.4.9
GENERATION_KNOWLEDGE_CHARS=120
ENRICHMENT_DELAY_SECONDS=30
ENRICHMENT_BATCH_SIZE=0
ENRICHMENT_URL_TEMPLATE=https://catalogue.example/api/products/{code}
ENRICHMENT_ALLOWED_HOSTS=catalogue.example
```

Les limites peuvent être ajustées sans modifier la base. Augmenter le nombre de candidats ou la longueur des notes augmente directement le contexte envoyé à Qwen3. Sans modèle d'URL et hôte autorisé, l'enrichissement externe reste volontairement bloqué ; la qualification locale reste disponible.

## Déploiement

1. Sauvegarder le volume `iaquote_iaquote_data`.
2. Publier le contenu de cette archive à la racine du dépôt.
3. Attendre la réussite de la CI et la publication de `ghcr.io/siivolabs/iaquote:latest` et `ghcr.io/siivolabs/iaquote:0.4.11.4`.
4. Dans Dockge : **Pull**, puis **Recreate/Deploy**.
5. Ne pas supprimer le volume et ne pas modifier ses permissions.
6. Vérifier : `curl -sS http://127.0.0.1:8094/api/health`.

Réponse attendue : `{"database":"ok","status":"ok","version":"0.4.11.4"}`.

## Développement

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
pytest
python -m app.diagnostics --pretty
flask --app 'app:create_app' run --host 0.0.0.0 --port 8094
```
