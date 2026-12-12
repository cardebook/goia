# Démarrage léger V2 — Au Bon Livre

Programme Windows pour inspecter les éléments au démarrage et ceux qui utilisent de la mémoire, puis modifier uniquement ceux explicitement choisis.

- Les éléments sensibles sont modifiables après confirmation. Windows peut refuser certains éléments protégés.
- Les entrées concernant tous les comptes, les services et les tâches planifiées demandent les droits administrateur. Relancer avec le même compte pour préserver l'accès aux sauvegardes.
- Les entrées classiques du registre Run et les fichiers dans les dossiers Démarrage peuvent être désactivés et restaurés. Les raccourcis et fichiers sont déplacés dans une sauvegarde locale.
- Les tâches planifiées sélectionnées sont désactivées pour tous leurs déclencheurs. Les services sélectionnés sont désactivés complètement, y compris au lancement manuel, jusqu'à restauration ; un service déjà en cours n'est pas arrêté immédiatement.
- La restauration refuse de remplacer une entrée ou un fichier existant, ou de modifier une tâche ou un service dont la configuration a changé depuis la sauvegarde. Certains programmes ou protections peuvent modifier ces paramètres ou refuser les changements.
- Les anciennes sauvegardes de la version 1 sont prises en charge. La sauvegarde reste locale. Certaines applications Windows et certains mécanismes de démarrage ne sont pas inventoriés.
- Un rapport facultatif peut être enregistré localement ; les chemins et lignes de commande n'y figurent pas.
- Les modifications s'appliquent uniquement aux éléments sélectionnés et confirmés. Elles ne désinstallent pas le programme. Dans le dossier Démarrage, un fichier exécutable lui-même, s'il y figure, est déplacé avec son contenu.
- Attention : désactiver des éléments de sécurité, Windows ou des pilotes peut causer un dysfonctionnement ou réduire la protection. Les sauvegardes ne garantissent pas la récupération si Windows ne démarre plus.
