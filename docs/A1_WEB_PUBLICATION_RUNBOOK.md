# A1 — Livraison web contrôlée et retour arrière

Statut initial : **NO_GO production** (issue #450). La qualification GitHub ne constitue pas une preuve de publication. Cette procédure ne déclenche aucune action externe et ne demande aucun secret dans une issue, un journal ou un document.

## 1. Choisir et figer le candidat

- Choisir un SHA complet de main dont tous les contrôles applicables ont réussi. Ne pas sélectionner un commit de PR non fusionnée.
- Vérifier que le run `Web A1 — artefacts des trois portails` est un run push réussi du même SHA ; relever le run, l'artefact, son digest SHA-256, la date d'expiration et les deux archives du manifeste. `deployed: false` est une preuve de construction seulement.
- Utiliser une branche `a1/web-release-*` figée au SHA choisi. Ne pas réutiliser une branche antérieure au contrôle préalable d'identité Netlify.
- Candidat retenu au 2 janvier 2027 : `06a194c50b33e55c34576203789337bb5033d5d6`, branche figée `a1/web-release-gift-06a194c`. Il contient le cadeau Livre I de #1502 et le contrat HTTP renforcé de #1501. L'ancien candidat 8505274 est historique et ne doit plus être sélectionné pour cette recette.
- CI : 62/62 workflows PR #1502 réussis, puis 51/51 workflows push du candidat réussis, sans échec. [PR #1502](https://github.com/M0rdr3x/BenoitCantin/pull/1502).
- [Run de construction 53306416102](https://github.com/M0rdr3x/BenoitCantin/actions/runs/53306416102), [artefact 18469601146](https://github.com/M0rdr3x/BenoitCantin/actions/runs/53306416102/artifacts/18469601146). Taille externe 78 678 090 octets. SHA-256 externe : `5971b4fb9c9289dffc02dc300d3fe4d011fb8a0363ed9e80abb35bcb53a06b6c`. Expiration : 16 janvier 2027 13:52:34 UTC. Métadonnées et manifeste du job relus ; archive non téléchargée ni re-hachée indépendamment.

Manifeste du candidat (event=push, deployed=false, SHA exact ci-dessus) :

| Contexte | Archive | Fichiers | Octets | SHA-256 interne |
| --- | --- | ---: | ---: | --- |
| Production | portails-production-06a194c50b33.zip | 727 | 39398680 | `3bff137c24c6909882e7d6d3f805dc24285182f8b61c7654b3bddd524fa3cf18` |
| Preview | portails-preview-06a194c50b33.zip | 727 | 39398681 | `45ea83fbfd2228af16080d78a8cc009a93e113bc6d403753b92c760293a8325d` |

Le [contrôle anonyme du cadeau](https://github.com/M0rdr3x/BenoitCantin/actions/runs/53306332150/job/165083312732) du 2 janvier 2027 à 13:50:46 UTC confirme HTTP 200, application/pdf, pièce jointe, nosniff, taille exacte et SHA-256 du maître, refus POST 405 et paramètre GET 404. La fonction dédiée version 1 est active, sans changement des droits du coffre. Cette preuve ne prouve pas l'affichage du bouton sur le domaine officiel. Le [relevé indépendant de l'accueil](https://github.com/M0rdr3x/BenoitCantin/actions/runs/53307715188/job/165087632313) du 2 janvier 2027 à 14:03:14 UTC confirme HTTP 200, une section cadeau, marqueur gift-v1, absence de compteur et d'ancien script, bouton natif vers l'URL exacte. Le contrat HTTP permanent doit désormais refuser un accueil qui perd ce bouton ou réintroduit le compteur. Il ne télécharge pas le PDF à chaque sondage, afin de limiter le trafic ; la preuve binaire distincte reste exigée.

## 2. Conditions opérateur avant tout envoi

Le propriétaire habilité vérifie dans les interfaces administratives :

- Le projet Netlify authentifié destiné au domaine officiel, son nom canonique exact (sans suffixe .netlify.app) et son identifiant ; configurer les secrets `NETLIFY_SITE_ID` et `NETLIFY_AUTH_TOKEN` dans GitHub Actions, sans les communiquer dans le chat ou le dépôt.
- L'état de Settings > Pages et la source effective de publication. Ne jamais publier la racine technique ; seule la sortie isolée `_site` est admissible.
- L'état actuel du DNS, le domaine canonique www, TLS et le deploy actuellement actif ; conserver le relevé dans un espace opérateur à accès restreint.
- Un deploy précédent connu sûr et restaurable, ou un plan de retrait vers un site public minimal sûr si le précédent exposait des sources. Ne pas rétablir une racine technique vulnérable. En l'absence de solution de retour sûre : NO_GO.

## 3. Préproduction sans promotion

Ouvrir [Netlify staging — deux deploys immuables](https://github.com/M0rdr3x/BenoitCantin/actions/workflows/deploy-netlify-staging.yml), sélectionner la branche figée et saisir :

| Champ | Valeur |
| --- | --- |
| expected_sha | `06a194c50b33e55c34576203789337bb5033d5d6` (sélectionner `a1/web-release-gift-06a194c`) |
| expected_site_name | nom réel du projet Netlify confirmé par le propriétaire |
| confirmation | STAGING_ONLY |

Le workflow doit confirmer l'identité par GET authentifié avant tout envoi, puis construire et tester deux deploys distincts du même projet. Aucun changement DNS ni promotion à cette étape. Ne jamais utiliser un projet anonyme, une URL supposée ou un ancien workflow pour contourner un refus. Un preview non indexable n'est pas nécessairement privé : ne jamais y placer de données personnelles ou de secrets.

Conserver le run réussi et son artefact `netlify-staging-proof.json`. Vérifier source_sha, site_name, les deux permalinks immuables distincts, production_promoted=false et dns_changed=false. Les tests HTTP doivent réussir sur les deux permalinks, pas seulement sur un alias ou la page d'accueil.

## 3 bis. Relevé public du 1er janvier 2027

Le [premier run d'observation directe](https://github.com/M0rdr3x/BenoitCantin/actions/runs/53174212392/job/164663049991) a confirmé à 17:36:05 UTC les quatre réponses HTTP 200 directes et conformes pour l'accueil, SINJIRA, Jeux et Serveurs de jeux. Le marqueur `/.well-known/release.json` retourne HTTP 404 ; la signature Netlify de l'accueil n'est pas confirmée. Le constructeur génère ce marqueur à partir du SHA exact dans l'artefact isolé ; il n'est pas un fichier versionné de la racine Jekyll. L'absence est compatible avec un rendu legacy mais ne démontre pas à elle seule l'hébergeur, la source de publication ou le SHA servi. Ne pas ajouter un SHA statique fictif au dépôt ni élargir les inclusions Jekyll pour masquer ce défaut.

Le [workflow d'observation A1](https://github.com/M0rdr3x/BenoitCantin/actions/workflows/live-portal-observation.yml) comporte des relevés indépendants du confinement des 34 chemins techniques, de l'identité HTTP de l'hébergeur et des en-têtes de quatre pages privées. Ils réutilisent le validateur existant sans téléchargement des corps techniques/privés, après auto-tests hors réseau. Ils s'exécutent sur un push main pertinent ou un lancement manuel sur main, indépendamment du résultat des portails. Les sondes quotidiennes restent dans publication-boundary-watch.yml pour ne pas les dupliquer. Une réussite de construction ne remplace pas ces relevés. Le [relevé direct 53200212806](https://github.com/M0rdr3x/BenoitCantin/actions/runs/53200212806) du 1er janvier 2027 à 21:11 UTC confirme 4/4 pages publiques conformes et 34/34 chemins techniques en HTTP 404. Le marqueur de version reste en 404 et la signature Netlify n'est pas confirmée. Les quatre pages privées canoniques échouent chacune sur les mêmes sept critères : Cache-Control non conforme et six en-têtes absents (X-Frame-Options, Referrer-Policy, Pragma, X-Content-Type-Options, Content-Security-Policy, Strict-Transport-Security). Aucun corps privé/technique n'a été lu. Ce relevé n'établit pas une fuite de données. La configuration Netlify prévoit déjà ces protections, mais son application effective reste à prouver. Le smoke de préproduction doit réutiliser le contrat privé strict du moniteur sur les quatre routes canoniques, sans lecture de corps ni redirection, et contrôler la CSP publique réellement prévue par la configuration (object-src 'none', frame-src self/Supabase/Turnstile uniquement). Le candidat 06a194c contient le contrat renforcé et le cadeau : il remplace 8505274.

## 4. Décision de publication et retour arrière

La promotion du deploy production-candidate exact et les éventuels changements DNS sont des opérations distinctes, sous contrôle du propriétaire. Aucun workflow de cette procédure ne les autorise automatiquement. Avant approbation : vérifier l'association au bon domaine, l'état des anciens services, le plan de retour arrière, l'absence de modifications Supabase implicites, et l'identité du candidat. Ne pas activer le mode Web Fracture suspendu.

Après promotion, vérifier le domaine officiel avec le même script de validation :

```sh
python3 scripts/validate_web_release_http.py https://www.benoitcantin.com/ --context production --expected-sha SHA_COMPLET --require-netlify
python3 scripts/validate_web_release_http.py https://benoitcantin.com/ --context production --check-apex-redirect
```

Remplacer SHA_COMPLET par le SHA réellement sélectionné. Exécuter également [Publication web — frontière technique live](https://github.com/M0rdr3x/BenoitCantin/actions/workflows/publication-boundary-watch.yml) via Run workflow sur main. Les trois jobs live (confidentialité, hébergement, en-têtes privés) doivent réussir, indépendamment du job d'auto-test. Exécuter également le [moniteur indépendant des expositions techniques](https://github.com/M0rdr3x/BenoitCantin/actions/workflows/live-public-security-boundary.yml) sur main et vérifier le job live, pas seulement son auto-test. Le moniteur quotidien ne remplace pas la preuve du SHA exact.

Contrôler visuellement PC et mobile : accueil trois portails, accès Romans, Jeux et Serveurs, navigation du compte, formulaires publics et liens de retour. Vérifier également que le compteur expiré a disparu et que le bouton natif du cadeau pointe exclusivement vers https://gpvivleexywljowcqkru.supabase.co/functions/v1/download-livre-i-cadeau, y compris sans JavaScript. La preuve du PDF direct ne remplace pas la vérification du bouton. Ne pas créer de compte réel ni traiter de données personnelles sans autorisation spécifique. L'inventaire serveur non vérifié doit rester indiqué comme tel.

Si un contrôle échoue : NO_GO, suspendre les nouvelles promotions, conserver les preuves non sensibles, restaurer uniquement le deploy sûr identifié au préalable ou appliquer le plan de retrait validé, puis répéter les contrôles HTTP. Ne pas déclarer un retour arrière réussi sans preuve réelle.

## 5. Registre de clôture de la livraison web (issue #450)

Relevé du 1er janvier 2027 : aucun run schedule/dispatch trouvé au SHA de main 1ddcf3a. Le connecteur ne permet pas de lire Settings > Pages (endpoint refusé) ni les règles de protection de main (403). Ces refus ne signifient ni absence de Pages ni absence de protection. Aucun accès Netlify ni déclenchement staging disponible par ce connecteur. Le propriétaire doit vérifier ces paramètres dans les interfaces officielles. Le constat et les contrôles de protection de main sont détaillés dans [A1_GITHUB_MAIN_PROTECTION.md](A1_GITHUB_MAIN_PROTECTION.md). Aucun secret n'est nécessaire dans le rapport.

Les sondes HTTP directes datées de la section 3 bis remplacent les observations antérieures de copies indexées, qui ne permettaient pas d'établir le statut HTTP réel. Le SHA actuellement servi reste inconnu. Exiger des sondes directes conformes avant toute décision GO.

Renseigner des preuves, pas des affirmations. Ne pas publier d'identifiants privés, jetons, exports de données ou configuration DNS sensible.

| Critère | Preuve attendue | État initial |
| --- | --- | --- |
| SHA et CI | SHA complet + run(s) réussis | PROUVÉ en CI pour 06a194c (51/51 push) |
| Construction isolée | artefact, digest, manifeste exact | PROUVÉ par le run et les métadonnées/manifeste ci-dessus ; re-hachage opérateur à effectuer |
| Identité et staging | run + preuve des deux deploys distincts | NON PROUVÉ |
| Source Pages / Netlify | contrôle administratif daté | NON PROUVÉ |
| Promotion | confirmation opérateur du deploy exact | NON PROUVÉ |
| SHA servi et identité hébergeur | smoke HTTP officiel réussi | NON PROUVÉ |
| Routes techniques et en-têtes privés | trois jobs live réussis | NON PROUVÉ |
| Navigation et ergonomie réelle | contrôle PC/mobile daté | NON PROUVÉ |
| Retour arrière | deploy sûr et preuve de procédure validée | NON PROUVÉ |

Clôturer #450 uniquement après preuves complètes, sans conclure qu'une erreur de récupération web est un HTTP 404. La clôture de la livraison web n'est pas à elle seule la certification A1 : inventaire serveurs, sécurité Supabase/RLS, sauvegarde-restauration, protection de branche et audit global restent des chantiers distincts. Aucun système ne peut être garanti sans faille.
