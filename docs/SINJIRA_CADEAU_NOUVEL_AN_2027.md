# SINJIRA — Cadeau du Nouvel An 2027

Le 1er janvier 2027, l’auteur demande explicitement de débloquer le PDF intégral gratuit annoncé à l’accueil, sans inscription ni paiement. Cette décision vise exclusivement cette édition et ce cadeau.

- Livre I, La Cendre du Jugement, 520 pages, 4 070 306 octets, PDF non chiffré. Fichier maître retrouvé dans l'archive privée et SHA-256 `537dbe86dad08c288d5f559707b888257c40ea6aadb89b5abfbbf9789e1825a6` vérifié localement.
- Objet hébergé : chemin fixe, MIME PDF, taille identique constatés en lecture seule ; son contenu doit être vérifié par la fonction avant toute réponse 200.
- Canal dédié `download-livre-i-cadeau` : GET anonyme uniquement, objet fixe, limite exacte d’octets et SHA-256 obligatoire. Aucun paramètre de document, lien Storage signé ou secret retourné. Le bucket reste privé, le PDF n'entre pas dans Git, get-private-book-url conserve JWT/droits/activation distincts.
- Ne pas fusionner la page annonçant le téléchargement avant qualification de la fonction, déploiement dédié, puis GET anonyme vérifié (200, MIME PDF, taille, SHA-256, pièce jointe). Vérifier aussi le refus POST et paramètres/chemins non approuvés. Si échec, conserver l'annonce non active.
- La publication est un cadeau public : les copies téléchargées ne sont pas révocables. Surveiller le quota de trafic du forfait. Aucun changement de forfait, DNS, RLS ou droits d'autres documents.

Cette livraison ciblée ne prouve pas la qualification A1 globale ni la migration Netlify.
