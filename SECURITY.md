# Sécurité

IAQuote est destiné à un réseau local de confiance. Ne publiez pas directement le port 8094 sur Internet. Placez l'application derrière un proxy authentifié si un accès distant est nécessaire.

- L'enrichissement sortant reste désactivé sans modèle d'URL et liste d'hôtes autorisés.
- Les secrets doivent être fournis par variables d'environnement, jamais intégrés à l'image.
- La base SQLite doit rester dans le volume `/data` et ne doit pas être ajoutée au dépôt.
- Les erreurs Ollama affichées sont tronquées et aucune réponse brute du modèle n'est persistée.