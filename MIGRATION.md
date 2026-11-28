# Migration depuis IAQuote 0.3.4

1. Sauvegarder le volume `iaquote_data` par précaution.
2. Publier le contenu de ce dossier à la racine du dépôt.
3. Laisser la CI tester puis publier l'image.
4. Dans Dockge, effectuer **Pull**, puis **Recreate/Deploy**.
5. Ne pas supprimer ni recréer le volume `iaquote_data`.
6. Vérifier `/api/health`, le catalogue, puis une proposition de test.

Au premier démarrage, l'application :

- conserve les colonnes et tables existantes;
- ajoute uniquement les colonnes V0.4.0 manquantes;
- conserve `stock_shop` et `stock_central` séparément;
- maintient l'ancien champ `stock` comme reflet du stock boutique;
- tente de reprendre les JSON techniques depuis les tables d'enrichissement historiques reconnues;
- ne remplace aucune correction manuelle existante lors des imports suivants.

Aucune base SQLite n'est incluse dans l'archive.
