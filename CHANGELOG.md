# Journal des versions

## 0.4.2 — Fiabilisation

- Correctif de création sur les bases historiques : `POST /api/generations` renseigne désormais tous les champs `NOT NULL` conservés dans `quotes` (`client_need`, `budget_ttc`, `strategy`, `quote_json`) sans reconstruire la table.
- Écriture adaptative compatible à la fois avec le schéma historique 0.3.x et le schéma neuf 0.4.2 ; données, identifiants et séquences SQLite préservés.
- Tests de non-régression sur une base historique de 279 produits, une ligne de devis existante et l'API de génération.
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
