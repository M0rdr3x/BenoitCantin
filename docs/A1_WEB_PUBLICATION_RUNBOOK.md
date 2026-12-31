# A1 — Livraison web contrôlée et retour arrière

Statut initial : **NO_GO production** (issue #450). La qualification GitHub ne constitue pas une preuve de publication. Cette procédure ne déclenche aucune action externe et ne demande aucun secret dans une issue, un journal ou un document.

## 1. Choisir et figer le candidat

- Choisir un SHA complet de main dont tous les contrôles applicables ont réussi. Ne pas sélectionner un commit de PR non fusionnée.
- Vérifier que le run `Web A1 — artefacts des trois portails` est un run push réussi du même SHA ; relever le run, l'artefact, son digest SHA-256, la date d'expiration et les deux archives du manifeste. `deployed: false` est une preuve de construction seulement.
- Utiliser une branche `a1/web-release-*` figée au SHA choisi. Ne pas réutiliser une branche antérieure au contrôle préalable d'identité Netlify.
- Exemple déjà qualifié au 31 décembre 2026 : `8d111197c16491a305bf3619769230e35d5dd1f0`, branche `a1/web-release-secure-8d11119`, 22/22 contrôles push, run [52990687263](https://github.com/M0rdr3x/BenoitCantin/actions/runs/52990687263), [artefact 18340930507](https://github.com/M0rdr3x/BenoitCantin/actions/runs/52990687263/artifacts/18340930507). Digest externe SHA-256 : `6624be6038c98567634aa5084922bcf6c3e4751e874afd5368985513ddc1afd5`. Expiration 14 janvier 2027 15:28:32 UTC. Cet exemple n'est pas une instruction de publier un SHA devenu obsolète.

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
| expected_sha | SHA complet du candidat qualifié |
| expected_site_name | nom réel du projet Netlify confirmé par le propriétaire |
| confirmation | STAGING_ONLY |

Le workflow doit confirmer l'identité par GET authentifié avant tout envoi, puis construire et tester deux deploys distincts du même projet. Aucun changement DNS ni promotion à cette étape. Ne jamais utiliser un projet anonyme, une URL supposée ou un ancien workflow pour contourner un refus. Un preview non indexable n'est pas nécessairement privé : ne jamais y placer de données personnelles ou de secrets.

Conserver le run réussi et son artefact `netlify-staging-proof.json`. Vérifier source_sha, site_name, les deux permalinks immuables distincts, production_promoted=false et dns_changed=false. Les tests HTTP doivent réussir sur les deux permalinks, pas seulement sur un alias ou la page d'accueil.

## 4. Décision de publication et retour arrière

La promotion du deploy production-candidate exact et les éventuels changements DNS sont des opérations distinctes, sous contrôle du propriétaire. Aucun workflow de cette procédure ne les autorise automatiquement. Avant approbation : vérifier l'association au bon domaine, l'état des anciens services, le plan de retour arrière, l'absence de modifications Supabase implicites, et l'identité du candidat. Ne pas activer le mode Web Fracture suspendu.

Après promotion, vérifier le domaine officiel avec le même script de validation :

```sh
python3 scripts/validate_web_release_http.py https://www.benoitcantin.com/ --context production --expected-sha SHA_COMPLET --require-netlify
python3 scripts/validate_web_release_http.py https://benoitcantin.com/ --context production --check-apex-redirect
```

Remplacer SHA_COMPLET par le SHA réellement sélectionné. Exécuter également [Publication web — frontière technique live](https://github.com/M0rdr3x/BenoitCantin/actions/workflows/publication-boundary-watch.yml) via Run workflow sur main. Les trois jobs live (confidentialité, hébergement, en-têtes privés) doivent réussir, indépendamment du job d'auto-test. Le moniteur quotidien ne remplace pas la preuve du SHA exact.

Contrôler visuellement PC et mobile : accueil trois portails, accès Romans, Jeux et Serveurs, navigation du compte, formulaires publics et liens de retour. Ne pas créer de compte réel ni traiter de données personnelles sans autorisation spécifique. L'inventaire serveur non vérifié doit rester indiqué comme tel.

Si un contrôle échoue : NO_GO, suspendre les nouvelles promotions, conserver les preuves non sensibles, restaurer uniquement le deploy sûr identifié au préalable ou appliquer le plan de retrait validé, puis répéter les contrôles HTTP. Ne pas déclarer un retour arrière réussi sans preuve réelle.

## 5. Registre de clôture de la livraison web (issue #450)

Renseigner des preuves, pas des affirmations. Ne pas publier d'identifiants privés, jetons, exports de données ou configuration DNS sensible.

| Critère | Preuve attendue | État initial |
| --- | --- | --- |
| SHA et CI | SHA complet + run(s) réussis | À relier au candidat choisi |
| Construction isolée | artefact, digest, manifeste exact | À relier au candidat choisi |
| Identité et staging | run + preuve des deux deploys distincts | NON PROUVÉ |
| Source Pages / Netlify | contrôle administratif daté | NON PROUVÉ |
| Promotion | confirmation opérateur du deploy exact | NON PROUVÉ |
| SHA servi et identité hébergeur | smoke HTTP officiel réussi | NON PROUVÉ |
| Routes techniques et en-têtes privés | trois jobs live réussis | NON PROUVÉ |
| Navigation et ergonomie réelle | contrôle PC/mobile daté | NON PROUVÉ |
| Retour arrière | deploy sûr et preuve de procédure validée | NON PROUVÉ |

Clôturer #450 uniquement après preuves complètes, sans conclure qu'une erreur de récupération web est un HTTP 404. La clôture de la livraison web n'est pas à elle seule la certification A1 : inventaire serveurs, sécurité Supabase/RLS, sauvegarde-restauration, protection de branche et audit global restent des chantiers distincts. Aucun système ne peut être garanti sans faille.
