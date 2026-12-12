# Démarrage léger — Au Bon Livre

Petit programme Windows qui montre les entrées de démarrage classiques, les processus et leur mémoire, et permet de désactiver puis de restaurer les entrées de l'utilisateur.

## Périmètre

- L'outil ne désinstalle aucune application. Il agit uniquement sur les entrées de registre Run et sur les raccourcis du dossier Démarrage du compte courant, après confirmation.
- Les entrées concernant tous les comptes sont affichées en lecture seule. Les services et tâches planifiées correspondant aux noms d'IA repérés sont affichés en lecture seule. D'autres services et tâches, et certaines applications du Microsoft Store, ne sont pas inventoriés.
- Les entrées qui paraissent relever de Windows, de la sécurité ou de pilotes sont protégées par une liste indicative. L'indice « IA possible » est à vérifier ; il ne signifie pas que l'élément peut toujours être désactivé.
- L'arrêt d'un processus est une action distincte, après confirmation, et peut fermer du travail non enregistré. Les processus dont l'identité est inaccessible et les éléments protégés sont bloqués.
- Les noms, chemins et lignes de commande nécessaires à la détection sont lus localement ; certaines lignes de commande peuvent être invisibles selon les autorisations. Les sauvegardes sont stockées localement dans le profil Windows et restaurables depuis l'application. Aucun transfert de données n'est effectué.

Pour compiler, voir le workflow Windows dans .github/workflows/. Il lance aussi des tests de désactivation et de restauration sur un profil Windows temporaire.

- Un rapport texte peut être enregistré sur demande pour être partagé. Les chemins et les lignes de commande n'y figurent pas.
