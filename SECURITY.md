# Sécurité opérationnelle

- L'application est prévue pour un réseau local ou un accès placé derrière l'authentification du reverse proxy.
- Définir une valeur `SECRET_KEY` aléatoire en production.
- L'enrichissement est inactif si `ENRICHMENT_URL_TEMPLATE` et `ENRICHMENT_ALLOWED_HOSTS` ne sont pas explicitement configurés.
- Seules les destinations HTTPS dont le nom d'hôte figure dans la liste d'autorisation sont acceptées.
- Un HTTP 403, un HTTP 429, une erreur de connexion ou un délai dépassé suspend la tâche.
- Le conteneur s'exécute sans privilèges, avec toutes les capacités Linux supprimées.
- Les vues client ne rendent pas les coûts d'achat, marges ni notes internes.
