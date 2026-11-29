# Migration vers IAQuote 0.4.2

La migration est exécutée au démarrage dans une transaction. Elle ne supprime ni ne renomme aucune table ou colonne. Elle ajoute uniquement la table `generation_runs_v4`, les index manquants et l'entrée de migration 7.

Le correctif de création de devis ne transforme pas la table `quotes`. À l'écriture, IAQuote détecte ses colonnes et renseigne aussi les champs obligatoires du schéma historique (`client_need`, `budget_ttc`, `strategy`, `quote_json`) lorsqu'ils existent. Les anciennes lignes, leurs identifiants et la séquence SQLite restent intacts.

## Procédure sûre

```bash
docker run --rm --user 0:0 -v iaquote_iaquote_data:/data:ro \
  -v "$PWD":/backup alpine sh -c 'cp /data/devisia.sqlite /backup/devisia-before-0.4.2.sqlite'
```

Déployer ensuite sans supprimer `iaquote_iaquote_data`. Les identifiants SQLite existants sont conservés, car aucune table historique n'est recréée et aucune séquence n'est réinitialisée.

Le test automatisé `tests/test_legacy_quote_creation.py` reconstruit le schéma `quotes` V0.3 réel, conserve 279 articles et un devis d'identifiant 41, puis vérifie que `POST /api/generations` crée le devis 42 en JSON sans erreur d'intégrité.

## Retour arrière

Arrêter 0.4.2, restaurer la sauvegarde si nécessaire, puis redéployer l'image 0.4.1. La nouvelle table de diagnostic peut également rester présente : 0.4.1 l'ignore.
