# SINJIRA — Cadeau du Nouvel An 2027

Le 1er janvier 2027, l’auteur demande explicitement de débloquer le PDF intégral gratuit annoncé à l’accueil, sans inscription ni paiement. Cette décision vise exclusivement cette édition et ce cadeau.

- Livre I, La Cendre du Jugement, 520 pages, 4 070 306 octets, PDF non chiffré. Fichier maître retrouvé dans l'archive privée et SHA-256 `537dbe86dad08c288d5f559707b888257c40ea6aadb89b5abfbbf9789e1825a6` vérifié localement.
- Objet hébergé : chemin fixe, MIME PDF, taille identique constatés en lecture seule ; son contenu doit être vérifié par la fonction avant toute réponse 200.
- Canal dédié `download-livre-i-cadeau` : GET anonyme uniquement, objet fixe, limite exacte d’octets et SHA-256 obligatoire. Aucun paramètre de document, lien Storage signé ou secret retourné. Le bucket reste privé, le PDF n'entre pas dans Git, get-private-book-url conserve JWT/droits/activation distincts.
- Ne pas fusionner la page annonçant le téléchargement avant qualification de la fonction, déploiement dédié, puis GET anonyme vérifié (200, MIME PDF, taille, SHA-256, pièce jointe). Vérifier aussi le refus POST et paramètres/chemins non approuvés. Si échec, conserver l'annonce non active.
- La publication est un cadeau public : les copies téléchargées ne sont pas révocables. Surveiller le quota de trafic du forfait. Aucun changement de forfait, DNS, RLS ou droits d'autres documents.

Cette livraison ciblée ne prouve pas la qualification A1 globale ni la migration Netlify.

## Qualification complémentaire

Le contrat historique du coffre reste inchangé. Le seul écart de configuration admis est le bloc cadeau exact, dont la suppression reproduit bit pour bit le blob Git SHA-1 historique 25ae374498856627279714cd35c462f567f21f88. Le nouveau blob complet 2de3587415784ec4fde793f2524f0fd50555261f est exigé ; toute autre dérive ou modification du JWT du coffre est rejetée. Le manifeste historique n'est pas réécrit et aucune autorisation de déploiement du coffre n'est créée. Les six fonctions sensibles restent exclues du déploiement générique. Les fixtures de ledger et les tests navigateur couvrent désormais ce contrat, sans requête distante.
