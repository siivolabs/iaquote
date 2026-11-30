# État de référence des défauts IAQuote 0.4.9

Ce document fige les défauts présents avant la création de la v0.4.10. La v0.4.10 ne les corrige pas : elle les transforme en contrôles reproductibles et les distingue des nouvelles régressions.

| ID | Catégorie | Attendu | Comportement v0.4.9 |
|---|---|---|---|
| CLS-001 | Classification | Arctic Freezer 36 = `cooler` | `cpu` |
| CLS-004 | Classification | Un boîtier n'est pas un refroidisseur | `cooling_kind = cpu_cooler` si la fiche mentionne le watercooling |
| NORM-001 | Normalisation | B550 EAGLE WIFI6 = socket AM4 | socket absent |
| NORM-002 | Normalisation | Core i5-12400F = socket LGA1700 | socket absent |
| NORM-003 | Normalisation | CS-110 = GPU max. 255 mm | valeur absente |
| NORM-004 | Normalisation | CS-110 = ventirad max. 138 mm | valeur absente |
| NORM-005 | Normalisation | Textorm TX350+ = 350 W | valeur normalisée absente ; le repli du validateur trouve 350 W |
| NORM-006 | Normalisation | G.Skill Aegis = 16 Go | capacité absente |
| NORM-007 | Normalisation | SSD 1 To = 1 000 Go | 1 Go |
| NORM-010 | Normalisation | Une correction manuelle remplace la valeur enrichie | socket indéterminé lorsque les deux valeurs diffèrent |
| COMP-009 | Compatibilité | Une hauteur de ventirad inconnue produit un avertissement | aucun diagnostic dimensionnel |

## Lecture des résultats

- **Réussi** : comportement de non-régression conforme.
- **Défaut connu** : échec identique à la référence v0.4.9 ; la v0.4.10 reste conforme à son périmètre.
- **Corrigé** : un contrôle historiquement défaillant passe dans une version ultérieure.
- **Échec/erreur** : nouvelle régression ou infrastructure de test défaillante.

Le référentiel embarqué exécute 39 contrôles : classification, normalisation, compatibilités, contraintes commerciales et prestations. Les gardes du processus enfant interdisent SQLite et le réseau ; aucun appel Ollama n'est possible.
