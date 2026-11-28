# Journal des versions

## 0.4.0

- Catalogue universel : matériel, logiciel, prestation et pack.
- Création et modification de tous les articles.
- Classification automatique par Qwen3 avec repli déterministe et correction manuelle.
- Caractéristiques techniques JSON dynamiques, fusion des données enrichies et des corrections manuelles.
- Champ facultatif de connaissances complémentaires.
- Statut commercial, disponibilité et disponibilité de la fiche externe rendus indépendants.
- Produits obsolètes en stock utilisables même si la fiche externe est introuvable.
- Génération de proposition à partir d'une demande libre, du budget et des contraintes.
- Contrôle applicatif des codes, prix, stocks, packs et compatibilités critiques connues.
- Alternatives à la demande et comparaison directe.
- Marge brute HT, taux de marque et taux de marge calculés côté application.
- Les prestations sans prix d'achat fournisseur sont valorisées à un coût direct nul dans les propositions; leur présence ne rend plus la marge globale indéterminée en mode de repli hors ligne.
- Suppression automatique des lignes déjà incluses dans un pack.
- Vues vendeur et client séparées; aucune donnée de coût ou de marge dans la vue client.
- Import CSV préservant les champs manuellement protégés.
- Migration SQLite additive vers le schéma 6.
- Enrichissement externe désactivé par défaut, soumis à une liste d'hôtes HTTPS autorisés et à un disjoncteur réseau.
