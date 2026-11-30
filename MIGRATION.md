# Migration vers IAQuote 0.4.11.3

La migration est exécutée au démarrage dans une transaction. Elle ne supprime, ne renomme et ne reconstruit aucune table ou colonne.

## Schéma 11 additif

La V0.4.11.3 conserve toutes les tables historiques et les ajouts de la V0.4.11 :

- `products.normalized_technical_json` : vue canonique régénérable ;
- `products.qualification_status` : `unqualified`, `qualified`, `needs_review`, `insufficient`, `not_applicable` ou `error` ;
- `products.qualification_issues_json` : anomalies et incertitudes explicites ;
- `products.qualification_confidence` ;
- `products.qualification_source_hash` : empreinte des sources utilisées ;
- `products.qualified_at` ;
- `qualification_runs` : historique synthétique des lots de qualification ;
- `qualification_runs.not_applicable_items` : compteur des accessoires et services sans grille technique applicable.

`technical_json` et `manual_technical_json` ne sont jamais remplacés par la migration. Les corrections manuelles restent prioritaires et le JSON normalisé peut être supprimé puis reconstruit à tout moment.

Les tables de devis, propositions, enrichissements et génération restent intactes. Aucun identifiant, aucune séquence et aucune clé étrangère historique n'est remappé.

## Procédure sûre

```bash
docker run --rm --user 0:0 -v iaquote_iaquote_data:/data:ro \
  -v "$PWD":/backup alpine sh -c 'cp /data/devisia.sqlite /backup/devisia-before-0.4.11.3.sqlite'
```

Déployer ensuite sans supprimer `iaquote_iaquote_data` et sans modifier l'utilisateur `10001:0`.

Après démarrage :

1. vérifier `/api/health` et la version `0.4.11.3` ;
2. ouvrir **Administration → Diagnostics** et exécuter les 46 contrôles ;
3. vérifier que 11 contrôles historiques sont indiqués comme corrigés et qu'aucune régression n'est signalée ;
4. ouvrir **Administration → Qualification du catalogue** ;
5. lancer d'abord la qualification de l'existant, puis examiner les états `needs_review`, `insufficient` et `not_applicable`.

L'enrichissement externe reste désactivé tant que `ENRICHMENT_URL_TEMPLATE` et `ENRICHMENT_ALLOWED_HOSTS` ne sont pas explicitement configurés.

La V0.4.11.3 ajoute une seule colonne de compteur à `qualification_runs`. Elle ne modifie aucune ligne de catalogue pendant la migration ; les statuts et JSON canoniques ne changent qu'au lancement volontaire de la qualification.

## Retour arrière

La V0.4.10 ignore les nouvelles colonnes et la nouvelle table. Un retour applicatif reste donc possible sans suppression de schéma. Restaurer la sauvegarde uniquement si les données créées ou qualifiées après le déploiement doivent elles aussi revenir à leur état antérieur.
