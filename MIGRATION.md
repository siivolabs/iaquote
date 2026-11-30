# Migration vers IAQuote 0.4.11.4

La migration est exécutée au démarrage dans une transaction. Elle ne supprime, ne renomme et ne reconstruit aucune table ou colonne.

## Schéma 12 additif

La V0.4.11.4 ajoute uniquement :

- `products.functional_family` : nature commerciale déterminée ;
- `products.identification_status` : `identified` ou `unidentified` ;
- `products.identification_source` : `manual`, `category`, `category_designation`, `designation`, `article_type` ou `unknown` ;
- `qualification_runs.identified_items` : compteur des articles identifiés sans grille technique PC.

Les colonnes historiques, dont `normalized_technical_json`, `qualification_status`, `insufficient_items` et `not_applicable_items`, sont conservées pour la compatibilité. Les deux anciens états ne sont plus produits après requalification.

`technical_json` et `manual_technical_json` ne sont jamais remplacés par la migration. Aucun identifiant, aucune séquence, aucun devis, enrichissement ou JSON source n'est remappé.

## Procédure sûre

```bash
docker run --rm --user 0:0 -v iaquote_iaquote_data:/data:ro \
  -v "$PWD":/backup alpine sh -c 'cp /data/devisia.sqlite /backup/devisia-before-0.4.11.4.sqlite'
```

Déployer ensuite sans supprimer `iaquote_iaquote_data` et sans modifier l'utilisateur `10001:0`.

Après démarrage :

1. vérifier `/api/health` et la version `0.4.11.4` ;
2. exécuter les 51 diagnostics ;
3. vérifier 11 contrôles historiques corrigés et aucune régression ;
4. ouvrir **Administration → Qualification du catalogue** ;
5. laisser « Uniquement les articles non traités » décoché et lancer la qualification complète ;
6. examiner uniquement les articles `À compléter`, en priorité les deux catégories initialement vides.

L'enrichissement externe n'est pas requis pour cette migration.

## Retour arrière

Les versions précédentes ignorent les nouvelles colonnes. Un retour applicatif reste possible sans suppression de schéma. Restaurer la sauvegarde uniquement si les qualifications créées après déploiement doivent elles aussi être annulées.
