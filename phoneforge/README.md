# PhoneForge SIP V0.1 — test de sonnerie réelle

Code de contrôle indépendant, sans Twilio ni IA. Baresip (BSD) pilote le SIP ; un opérateur autorisé assure la terminaison vers les mobiles français. Aucun compte, numéro réel ou secret n'est inclus.

## Prérequis

1. Créer un compte d'essai auprès d'un opérateur SIP (ex. [Peoplefone](https://www.peoplefone.com/fr-fr/clients/produits/telephonie/peoplefone-sip-trunk)). Vérifier crédit, appels mobiles, règles d'utilisation et absence d'engagement payant avant d'appeler.
2. Installer [Baresip](https://github.com/baresip/baresip) sur le PC ou un environnement Linux compatible. Configurer une instance dédiée avec les paramètres SIP de l'opérateur dans son fichier accounts local, jamais dans GitHub. Vérifier l'enregistrement de la ligne.
3. Dans son fichier config, activer le module ctrl_tcp (module_app ctrl_tcp.so sur Linux, adapter au système), avec ctrl_tcp_listen 127.0.0.1:4444. Ne jamais exposer ce port sur Internet : il n'a pas d'authentification applicative. Désactiver tout rappel automatique. Vérifier que l'instance n'a aucun autre appel.
4. Lancer Baresip puis, depuis ce répertoire, exécuter :

    python ring.py --domain DOMAINE_SIP_FOURNI_PAR_OPERATEUR

Le programme demande le numéro et une confirmation explicite ; un seul appel, 15 secondes par défaut, demande de raccrochage au décroché ou au délai. Vérifier physiquement la sonnerie et la fermeture ; CALL_RINGING est un signal SIP, pas une preuve de sonnerie physique. En cas de panne, raccrocher manuellement dans Baresip. Pas de relance automatique.

## Tests

    python -m unittest -v test_ring

Tests hors ligne : normalisation et protocole de contrôle. Aucun appel réel ni compte SIP configuré à la création de ce module. Pas de déploiement Render : aucun opérateur actif, le port de contrôle reste local. Une fois la téléphonie validée, VoiceForge pourra être raccordé au flux audio (non implémenté ici).
