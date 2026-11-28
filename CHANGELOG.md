# Changelog

## 0.3.3 — disjoncteur réseau et reprise contrôlée

- Limite l'enrichissement à un worker et une requête simultanée.
- Porte le délai prudent par défaut à 15 secondes et limite chaque lot à 20 requêtes.
- Suspend toute la tâche au premier HTTP 403, HTTP 429, refus de connexion,
  dépassement de délai ou HTTP 5xx.
- Respecte `Retry-After` et refuse une reprise trop précoce.
- Replace la référence interrompue en attente au lieu de l'enregistrer comme un
  échec produit ; aucune cascade d'erreurs réseau n'est créée.
- Persiste dans SQLite le motif, l'erreur, la date de suspension et l'échéance de reprise.
- Exige une reprise manuelle après un blocage, la fin d'un lot prudent ou un
  redémarrage ayant interrompu le worker.
- Ajoute le bouton de reprise contrôlée et le diagnostic de suspension dans l'interface.
- Ajoute la migration additive de schéma 4, sans suppression ni remplacement de données.

## 0.3.2 — migrations automatiques des bases existantes

- Corrige `table enrichment_jobs has no column named updated_at` sur les bases déjà en production.
- Ajoute un registre de migrations versionné et `PRAGMA user_version`.
- Exécute les migrations dans une transaction immédiate, uniquement avec des ajouts de colonnes et des mises à jour de compatibilité.
- Préserve les 291 produits, les enrichissements, les tâches, les éléments de tâche et les devis historiques.
- Prend en charge les anciennes tables `products` sans `id`, `enrichment_job_items` sans `id` et les champs de devis V0.3.1.
- Vérifie `POST /api/enrich/jobs` puis l'enrichissement déterministe de `S0111966` jusqu'à SQLite.
- Rend l'import catalogue et la création de devis compatibles avec les contraintes `NOT NULL` historiques.
- Publie l'image sous `ghcr.io/siivolabs/iaquote:latest`.

## 0.3.2 — compatibilité des tâches SQLite V0.3.1

- Supprime toute dépendance à une colonne `id` dans `enrichment_job_items`.
- Lit et traite les anciennes tâches utilisant la clé composée `(job_id, product_code)`.
- Ajoute des régressions HTTP pour `/enrichment` et `/api/enrich/jobs/current` sur une base héritée.
- Vérifie également la reprise du worker sur ce schéma historique.
- Publie l'image Docker dans GHCR après réussite des tests sur la branche `main`.
- Conserve le volume SQLite, l'interface sombre et la recherche directe par code configurée par l'environnement.

## 0.3.2 — correctif GitHub Actions

- Rend `app` importable comme paquet Python et expose `create_app`.
- Installe le projet avant les tests et utilise `python -m pytest`.
- Ajoute une vérification d'import hors de la racine du dépôt.
- Conserve la recherche directe par code article et la chaîne redirection → validation → extraction → SQLite.
- Conserve l'import idempotent, les tâches récupérables, les statistiques globales, les devis vérifiés et le thème sombre.
