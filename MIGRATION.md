# Migration vers IAQuote 0.4.2

La migration est exécutée au démarrage dans une transaction. Elle ne supprime ni ne renomme aucune table ou colonne. Elle ajoute uniquement la table `generation_runs_v4`, les index manquants et l'entrée de migration 7.

Le correctif de création de devis ne transforme pas les tables `quotes`, `quote_requests_v4`, `proposals_v4` ou `proposal_lines_v4`. À l'écriture, IAQuote détecte leurs colonnes et applique le modèle déjà présent :

- `quotes` reçoit aussi les champs historiques obligatoires (`client_need`, `budget_ttc`, `strategy`, `quote_json`) lorsqu'ils existent ;
- le schéma V0.4 historique conserve `client_name`, `constraints_text` et la relation `proposals_v4.quote_id -> quote_requests_v4.id` ;
- le schéma compact V0.4.2 conserve sa relation par `quotes.id` ;
- les lignes de proposition remplissent soit l'instantané historique riche (`designation`, `article_type`, `unit_sale_ttc`, stocks, caractéristiques et connaissances), soit les colonnes compactes correspondantes.

Aucune colonne `quote_id` n'est ajoutée artificiellement à une table historique et aucune clé existante n'est remappée. Les anciennes lignes, leurs identifiants et les séquences SQLite restent intacts.

## Procédure sûre

```bash
docker run --rm --user 0:0 -v iaquote_iaquote_data:/data:ro \
  -v "$PWD":/backup alpine sh -c 'cp /data/devisia.sqlite /backup/devisia-before-0.4.2.sqlite'
```

Déployer ensuite sans supprimer `iaquote_iaquote_data`. Les identifiants SQLite existants sont conservés, car aucune table historique n'est recréée et aucune séquence n'est réinitialisée.

Le test automatisé `tests/test_legacy_quote_creation.py` reconstruit les schémas réels des quatre tables, conserve 279 articles, le devis 41, la demande 7, la proposition 11 et la ligne 21, puis crée le devis 42, la demande 8 et la proposition 12 avec ses instantanés complets. Un test HTTP synchrone couvre également `POST /api/generations`, le suivi terminé et l'ouverture de la vue vendeur lorsque Flask est installé.

## Retour arrière

Arrêter 0.4.2, restaurer la sauvegarde si nécessaire, puis redéployer l'image 0.4.1. La nouvelle table de diagnostic peut également rester présente : 0.4.1 l'ignore.
