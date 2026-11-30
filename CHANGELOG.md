# Journal des versions

## 0.4.11.4 — Identification commerciale universelle

- Référentiel category-first couvrant les 75 catégories non vides du catalogue observé, indépendant du moteur de devis.
- Nouvel état `identified` pour les produits correctement reconnus qui ne nécessitent aucune grille technique PC.
- `needs_review` réservé aux catégories réellement inconnues et aux données indispensables manquantes.
- Résolution déterministe des catégories vides par désignation et de la catégorie ambiguë `Alimentation`.
- Stockages amovible et externe exclus de la présélection du disque système.
- Migration additive vers le schéma 12 avec famille, statut/source d'identification et compteur `identified_items`.
- 51 diagnostics isolés et tests de couverture du référentiel complet.
- Version, santé, paquet Python et tag de publication mis à jour vers `0.4.11.4`.

## 0.4.11.3 — Qualification par famille fonctionnelle

- Classification hiérarchique de la RAM, du stockage amovible, du stockage externe, des alimentations complètes et des accessoires d'alimentation.
- Grilles de qualification distinctes : aucune interface NVMe exigée pour une carte mémoire ou un disque externe, aucune puissance PSU exigée pour un adaptateur.
- Nettoyage des champs canoniques automatiques hors contexte sans réécriture de `technical_json` ni perte des corrections manuelles.
- Nouvel état `not_applicable` et compteur de lot dédié pour séparer les accessoires et services des fiches insuffisantes.
- Ajout des diagnostics `CLS-007` à `CLS-009` et de tests couvrant les quatre références réelles observées.
- Migration additive vers le schéma 11 : une colonne de compteur sur `qualification_runs`, sans reconstruction de table ni changement d'identifiant.
- Version, santé, paquet Python et tag de publication mis à jour vers `0.4.11.3`.

## 0.4.11.2 — Mémoire gaming et corrections ciblées verrouillées

- Distinction explicite des cartes microSD/SDHC/SDXC et de la RAM malgré la catégorie générique « Mémoire ».
- Minimum vérifiable de 16 Go de RAM pour un PC gaming neuf, avec prise en charge de plusieurs modules.
- Priorité de présélection accordée aux références de 16 Go et plus.
- Extraction de la hauteur d'un ventirad depuis une valeur textuelle composée telle que `Dimensions: Hauteur (ventilateur inclus) 150 mm`.
- Fusion déterministe des corrections : seules les familles impliquées par les erreurs peuvent être remplacées.
- Traçabilité des références proposées et conservées à chaque tentative dans `generation_events_v4`, sans journaliser la réponse complète ni le raisonnement du modèle.
- Ajout des diagnostics `CLS-006`, `NORM-012` et `COMM-008`, plus cinq tests ciblés de non-régression.
- Schéma SQLite 10, volume, identifiants, catalogue source et enrichissements inchangés.

## 0.4.11.1 — Politique de refroidissement simplifiée

- Suppression de l'avertissement systématique lorsque la capacité thermique d'un ventirad n'est pas publiée.
- Maintien du contrôle bloquant lorsqu'une capacité ou recommandation constructeur explicite est insuffisante.
- Socket et encombrement conservés comme contrôles mécaniques prioritaires.
- Arbitrage Qwen3 explicité selon le processeur, l'usage, le silence et le budget, sans invention de puissance thermique.
- Réparation déterministe : préférence aux compatibilités physiques documentées avant le prix.
- Ajout du diagnostic `COMP-010` et de tests de non-régression ciblés.
- Schéma SQLite 10, volume, identifiants, catalogue et enrichissements inchangés.

## 0.4.11 — Qualification traçable et ergonomie d'administration

- Correction des 11 défauts figés par le référentiel v0.4.10 : classification des refroidissements, sockets AM4/LGA1700, dimensions, puissance, capacités et priorité des corrections manuelles.
- Ajout d'une qualification persistée du catalogue : le JSON enrichi reste intact et une vue canonique séparée est enregistrée avec état, confiance, anomalies, empreinte de source et date.
- Migration additive vers le schéma 10 : six colonnes de qualification sur `products` et table d'historique `qualification_runs`, sans reconstruction ni changement d'identifiant.
- Nouvel écran **Administration → Qualification du catalogue** pour traiter l'existant et contrôler les cas ambigus ou insuffisants.
- Les modifications manuelles et les futurs enrichissements déclenchent le même moteur de qualification ; une donnée contradictoire est signalée au lieu d'être inventée.
- Restauration du bouton d'enrichissement avec traitement séquentiel, hôtes explicitement autorisés, JSON uniquement et suspension immédiate sur HTTP 403/429 ou indisponibilité réseau.
- Nouveau devis et Catalogue restent dans la navigation principale ; Enrichissement, Historique, Diagnostics et Qualification sont regroupés sous Administration. La racine ouvre directement le nouveau devis.
- Export des diagnostics au format JSON ou CSV depuis le même référentiel isolé.
- Thème, moteur de devis, prestations, volume SQLite, identité Docker et données historiques préservés.
- Version, santé, paquet Python et tag de publication mis à jour vers `0.4.11`.

## 0.4.10 — Référentiel de tests et centre de diagnostics

- Ajout de 39 diagnostics déterministes répartis en cinq catégories : classification, normalisation, compatibilités, contraintes commerciales et prestations.
- Les diagnostics sont exécutables depuis `python -m app.diagnostics` et depuis l'écran d'administration **Diagnostics** ; l'interface et la ligne de commande utilisent exactement le même référentiel.
- Chaque catégorie s'exécute dans un processus enfant prédéfini ; les accès SQLite et réseau sont bloqués, aucun appel Ollama n'est possible et aucune commande fournie par le navigateur n'est exécutée.
- Les résultats affichent la version testée, les réussites, les défauts connus, les défauts corrigés et les nouvelles erreurs, avec le détail du composant et du résultat attendu.
- L'état de référence v0.4.9 documente 11 défauts existants. Ils restent visibles comme défauts connus et ne sont ni masqués ni comptés comme réussites.
- Aucun défaut fonctionnel de classification, normalisation ou compatibilité n'est corrigé dans cette version ; les règles commerciales, les prestations, les autres écrans et le moteur de génération restent inchangés.
- Schéma SQLite 9, volume, identifiants, données, Docker, Ollama et variables de génération inchangés.
- Version, santé, package Python et tag de publication mis à jour vers `0.4.10`.

## 0.4.9 — Proposition toujours consultable et budget non bloquant

- Le budget TTC devient une cible commerciale et non un plafond : la tolérance fixe de 150 € ne bloque plus l'enregistrement.
- Tout dépassement est chiffré dans un avertissement visible ; Qwen3 reçoit l'instruction de préserver la complétude et la qualité technique minimale lorsque le budget est irréaliste.
- Après les tentatives de correction, le dernier résultat structuré exploitable est enregistré même s'il conserve des erreurs ; son état `incomplete` et ses contrôles non résolus sont affichés au vendeur.
- Une proposition principale en erreur reste sélectionnée dans l'historique et ouvre automatiquement sa fiche vendeur au lieu d'aboutir à un écran d'échec sans devis.
- Les erreurs de refroidissement CPU déclenchent une réparation déterministe à partir des ventirads réellement disponibles ; le moins cher supprimant les erreurs bloquantes est injecté avant la revalidation.
- Une prestation cochée mais absente du catalogue devient un avertissement visible sur le résultat plutôt qu'un arrêt préalable à la génération.
- Les erreurs finales restent enregistrées dans `generation_runs_v4.validation_errors_json` même lorsque le traitement se termine avec une proposition consultable.
- Une indisponibilité Ollama avant toute réponse structurée exploitable demeure un échec explicite ; aucun devis arbitraire n'est inventé sans sortie du modèle.
- Schéma SQLite 9, volume Docker, identifiants, catalogue, références de prestations et données enrichies inchangés.
- Version, santé, package Python et tag Docker mis à jour vers `0.4.9`.

## 0.4.8.1 — Références de prestations déterministes

- Les cases Montage PC, Mise à jour BIOS et Installation système préfèrent désormais explicitement les références catalogue `106002`, `S1960012` et `C03E0001`.
- La référence `S1960012` est reconnue comme `bios_update` même avec la désignation réelle « Mise à jour du BIOS / UEFI ».
- La détection historique par catégorie et désignation reste disponible en repli afin de préserver les catalogues existants.
- Le budget réservé, la présélection et l'injection finale utilisent tous la même référence préférée ; Qwen3 ne choisit toujours aucune prestation.
- Schéma SQLite 9, volume Docker, identifiants, catalogue et données enrichies inchangés.
- Version, santé, package Python et tag Docker mis à jour vers `0.4.8.1`.

## 0.4.8 — Prestations explicites et normalisation technique

- Quatre cases indépendantes pilotent montage, mise à jour BIOS, installation Windows et licence Windows ; la licence est décochée par défaut.
- Les prestations ne sont plus confiées à Qwen3 : IAQuote réserve leur coût, ajoute exactement les lignes cochées et refuse explicitement une prestation absente du catalogue.
- Les variantes conservent les choix de prestations de la demande source et les lignes non cochées ne peuvent pas réapparaître.
- Nouvelle couche de normalisation calculée en lecture seule, sans réécriture de `technical_json` et avec priorité aux corrections de `manual_technical_json`.
- Interprétation des libellés enrichis réellement observés : `Support du processeur`, `Contrôleur mémoire`, `Format de mémoire`, `Ventilateur fourni`, `NVMe`, `Consommation`, `Longueur` et `Epaisseur`.
- `NVMe: Non` est traité comme faux et ne peut plus être confondu avec un SSD NVMe du seul fait que la clé existe.
- Les sockets, générations DDR, formats DIMM, refroidisseurs fournis, puissances et dimensions normalisés alimentent les filtres et le validateur déterministe.
- Compatibilité ascendante maintenue pour les demandes anciennes sans instantané de cases ; schéma SQLite 9, volume Docker, identifiants et données enrichies inchangés.
- Version, santé, package Python et tag Docker mis à jour vers `0.4.8`.

## 0.4.7 — Écriture historique et validation déterministe

- Création et modification d'articles adaptées par `PRAGMA table_info(products)` : `imported_at` est renseigné à la création lorsqu'il existe, puis préservé à la modification ; aucun schéma historique n'est reconstruit.
- Coût d'achat inconnu conservé à `NULL`, JSON technique validé, doublons de référence refusés et erreurs SQLite rendues dans le formulaire plutôt qu'en page HTTP 500.
- Contrôles bloquants renforcés sur sockets et générations CPU, DDR4/DDR5, DIMM/SO-DIMM, refroidissement CPU, dimensions GPU/boîtier, puissance et connectique PSU.
- SSD NVMe maintenu par défaut, sauf demande explicite de SATA, réemploi ou réparation.
- Arbitrage gaming fondé sur le coût complet CPU + carte mère + RAM + refroidissement, après réservation des prestations, afin d'éviter de sacrifier le GPU.
- Rôles distincts pour montage, mise à jour BIOS, installation système et licence Windows ; une prestation requise indisponible produit un état « À vérifier » au lieu de disparaître silencieusement.
- Alternatives tenues de préserver les prestations et les performances essentielles ; bascule AMD/Intel et validation différentielle conservées.
- États vendeur honnêtes : Validée, À vérifier, Invalide et Corrigée uniquement après revalidation complète.
- Aucun changement du schéma 9, du volume `iaquote_iaquote_data`, de l'utilisateur Docker `10001:0`, des identifiants, enrichissements ou données SQLite.
- Version, santé, package Python et tag Docker mis à jour vers `0.4.7`.

## 0.4.6 — Classification fonctionnelle stable

- La fonction principale d'un article suit désormais une hiérarchie explicite : correction vendeur, catégorie commerciale, désignation, puis inférence technique en dernier recours.
- Les informations secondaires issues de l'enrichissement, notamment un ventilateur ou un ventirad fourni, ne peuvent plus transformer un processeur Ryzen/Core en ventilateur de boîtier.
- Les catégories de refroidissement restent prioritaires dans leur propre famille afin qu'un `CPU cooler` soit reconnu comme ventirad, et non comme processeur.
- Tests de non-régression sur Ryzen 5 5500, Ryzen 3 3200G Wraith Stealth, Intel Core, RTX avec ventilateurs, Arctic P12 et Arctic Freezer 36.
- Le filtre commercial gaming revoit les processeurs réels : Ryzen 3/Core 3 restent refusés, Ryzen 5/Core 5 et supérieurs restent candidats.
- Aucun changement du schéma 9, du volume SQLite, des données enrichies ni de l'identité Docker.
- Version, santé, package Python et tag Docker mis à jour vers `0.4.6`.

## 0.4.5 — Compatibilités, valeur d'usage et suivi temps réel

- Refus des modules SO-DIMM dans une tour de bureau et contrôle explicite du format mémoire.
- Séparation des ventilateurs de boîtier et des refroidissements CPU ; contrôle du socket d'un ventirad et de la présence d'un refroidissement fourni avec le processeur.
- Validation différentielle des performances GPU : une alternative gaming ne peut plus sacrifier fortement l'usage principal pour réduire le prix.
- Positionnement du boîtier selon l'usage et correction des surcoûts bureautiques sans bénéfice justifié.
- Lecture récursive des consommations CPU/GPU, prise en charge d'alias supplémentaires et détection de la puissance PSU dans les désignations.
- Trois états vendeur explicites : validée, à vérifier et invalide.
- Progression réelle en langage courant et journal technique consultable pendant les générations principales et alternatives.
- Migration additive vers le schéma 9 avec `generation_events_v4`, sans modification des tables ni identifiants historiques.
- Version, santé, package Python et tag Docker mis à jour vers `0.4.5` ; volume et identité Docker inchangés.

## 0.4.4 — Alternatives réelles et cohérence commerciale

- La marque demandée par une variante AMD/Intel prend désormais priorité sur la contrainte de la proposition source.
- Validation différentielle des variantes : une copie identique n'est jamais enregistrée comme alternative réussie.
- Une bascule AMD/Intel doit remplacer le processeur et, lorsque la marque source diffère, adapter la carte mère ; la compatibilité de socket reste contrôlée.
- La page vendeur suit la variante jusqu'à son résultat puis l'ouvre automatiquement ; le bouton de comparaison inclut la proposition source.
- Filtrage commercial préalable des Ryzen 3/Core 3 et chipsets d'entrée de gamme identifiés pour les PC gaming neufs.
- Ryzen 5/Core 5 minimum pour le gaming et SSD NVMe par défaut, avec exception explicite pour SATA, réparation ou réemploi.
- Estimation de la consommation CPU/GPU, ajout de 50 W pour le reste de la configuration et réserve de 30 % pour les pics.
- Refus d'une alimentation insuffisante et correction d'un surdimensionnement d'au moins 150 W lorsqu'une option suffisante et moins chère existe, sauf bénéfice qualité/évolution explicitement justifié.
- Version, santé, package Python et tag Docker mis à jour vers `0.4.4` sans changement du schéma 8, du volume ou des identifiants Docker.

## 0.4.3 — Contexte compact et raisonnement par élimination

- Remplacement du catalogue exhaustif par une présélection diversifiée et plafonnée à 60 candidats par défaut.
- Représentation compacte : code, désignation, rôle, marque, prix, stock, caractéristiques utiles et note métier bornée.
- Méthode vendeur explicite : fonctions indispensables, repères budgétaires par fonction et priorités Fortnite/Roblox.
- Budget cible avec tolérance commerciale configurable de 150 €, refusée au-delà et obligatoirement justifiée lorsqu'elle est utilisée.
- Préférence NVIDIA souple pour les usages gaming, sans élimination des alternatives AMD.
- Validation finale sur les fiches techniques complètes conservées dans SQLite.
- Corrections ciblées qui conservent les choix valides de la proposition précédente.
- Télémétrie Ollama native : tokens d'entrée, tokens de sortie, appels modèle, taille des prompts et durée.
- Migration additive et idempotente vers le schéma 8, sans modification des relations historiques.
- Numéro de version, santé, package Python et tag Docker mis à jour vers `0.4.3`.

## 0.4.2 — Fiabilisation

- Correctif de création sur les bases historiques : `POST /api/generations` renseigne désormais tous les champs `NOT NULL` conservés dans `quotes` (`client_need`, `budget_ttc`, `strategy`, `quote_json`) sans reconstruire la table.
- Réconciliation complète des deux schémas V0.4 de `quote_requests_v4` : les bases historiques conservent `client_name`, `constraints_text` et la relation `proposals_v4.quote_id -> quote_requests_v4.id`, tandis que les installations neuves liées à `quotes` restent prises en charge.
- Écriture adaptative des instantanés de `proposal_lines_v4`, qu'ils utilisent les colonnes historiques riches (`designation`, `unit_sale_ttc`, stocks et données techniques) ou les colonnes compactes V0.4.2.
- Historique, variantes et vues vendeur/client compatibles avec les deux modèles de relation, sans ajouter de colonne ambiguë ni réécrire les clés existantes.
- Les échecs d'initialisation de `POST /api/generations` sont renvoyés en JSON au lieu d'une page HTML.
- Tests de non-régression sur le schéma historique réel : 279 produits, devis 41, demande 7, proposition 11 et ligne 21 préservés, puis création complète du devis 42 jusqu'à la proposition 12.
- CI complète : tests, paquet Python, image Docker et publication GHCR des tags `latest` et `0.4.2` sur `main`.
- Suppression du fallback automatique qui présentait une sélection déterministe comme un devis.
- Présélection intelligente selon demande, budget, contraintes, stock, pertinence, ventes et données techniques.
- Couverture obligatoire des composants d'un PC fonctionnel.
- Contrôle du processeur AMD/Intel, du budget, des stocks et des incompatibilités connues.
- Jusqu'à deux corrections automatiques de la réponse Qwen3.
- Échec explicite sans proposition enregistrée si Ollama est indisponible ou si la réponse demeure invalide.
- Progression réelle : analyse, présélection, génération, correction, validation et enregistrement.
- Diagnostic persistant : modèle, étape, tentatives, durée, nombre de candidats et motif d'échec.
- Schéma 7 strictement additif ; identité Docker, volume et données 0.3.x/0.4.1 préservés.

## 0.4.1

- Identité Docker historique `10001:0` et compatibilité du volume SQLite.
- Catalogue universel, propositions, alternatives, comparaison, marges, packs et vues vendeur/client.
