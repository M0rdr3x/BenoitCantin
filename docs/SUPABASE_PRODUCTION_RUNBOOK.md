# SINJIRA™ — Runbook Supabase production

## Règle absolue

Ne jamais exécuter un `supabase db push --linked` directement depuis le dossier `supabase/migrations/` du dépôt contre la production SINJIRA™.

Le dépôt conserve deux réalités complémentaires :

- `supabase/migrations/` : historique **fonctionnel de reconstruction**, utilisé pour recréer/tester une base neuve;
- `supabase/production-migration-ledger.txt` : versions **réellement enregistrées** dans la production liée.

L’historique de reconstruction contient du SQL consolidé et des timestamps de travail qui ne correspondent pas tous au registre distant. Le workspace protégé `.prod-workspace/supabase` est donc obligatoire pour toute opération générique liée à la production.

## Voie générique unique — `Supabase production — prévol / synchronisation contrôlée`

Le seul workflow générique autorisé à préparer ou appliquer une synchronisation Supabase production est `.github/workflows/supabase-production-preflight.yml`.

L’ancien workflow `.github/workflows/supabase-production-safe.yml` est retiré et ne doit pas être recréé. Réduire la production à une seule voie générique évite des conditions d’écriture divergentes et rend l’audit du déploiement plus simple.

Son nom de run doit rendre l’intention visible :

- push ou pull request : `Supabase production — PRÉVOL`;
- lancement manuel avec `apply=false` : prévol seulement;
- lancement manuel avec `apply=true` : `Supabase production — APPLICATION DEMANDÉE`.

Le workflow canonique sépare désormais trois frontières dans le même fichier :

1. `local-preflight` — validations strictement locales, sans secret production et sans Supabase CLI;
2. `remote-preflight` — lancement manuel uniquement, avec lectures distantes, lint et `db push --dry-run`, sans écriture;
3. `apply-production` — seule zone générique autorisée à écrire, uniquement après le prévol local et distant, avec confirmation explicite et rattachement à l’Environment GitHub `production`.

Cette séparation est volontaire : un contrôle qui lit la production ne doit pas automatiquement posséder le droit de la modifier.

### Push et pull request

Un push ou une pull request ne doit jamais recevoir les secrets de connexion Supabase production, exécuter un contrôle distant authentifié ni modifier Supabase production.

Sur ces événements, le workflow reste **strictement local**. Il peut seulement :
- valider le dépôt, le ledger, le lot revu et les contrats de sécurité;
- construire le workspace protégé.

La Supabase CLI elle-même ne doit être ni installée ni vérifiée sur `pull_request` ou `push`; son installation et sa vérification sont réservées au lancement manuel `workflow_dispatch`.

Les étapes qui référencent `SUPABASE_ACCESS_TOKEN`, `SUPABASE_DB_PASSWORD` ou un autre secret production doivent être inaccessibles sur `pull_request` et `push`, même pour une branche interne au dépôt. Cette séparation reste obligatoire indépendamment des protections de branche GitHub.

Un run vert de PR ou de push signifie **prévol local réussi**, pas « production validée à distance » et pas « production synchronisée ».

### Lancement manuel `apply=false`

Le lancement manuel `workflow_dispatch` avec `apply=false` est la seule voie générique autorisée à utiliser les secrets de connexion pour un prévol distant en lecture/non destructif.

Il exige les secrets de connexion afin que les contrôles distants soient réellement exécutés. Il peut lier le workspace protégé, lire l’inventaire et l’historique, exécuter les lints et `db push --dry-run`, mais `apply=false` interdit toute écriture.

La valeur de confirmation par défaut est `PREFLIGHT_ONLY`. Elle doit rester non mutante. Le prévol distant est réservé à `main`, même avec `apply=false`, et exige cette valeur exacte. Les entrées manuelles sont transmises par variables d’environnement locales à l’étape de validation, jamais interpolées directement dans le shell. Vérifier également les restrictions de branches et les secrets de l’environment GitHub côté serveur : le YAML seul ne protège pas contre un workflow modifié sur une branche non fiable.

Un run vert avec `apply=false` signifie **prévol distant réussi**, pas « production modifiée ». Les trois jobs utilisent le SHA exact de l’événement et vérifient HEAD avant les opérations. Un résumé distant ne peut annoncer un prévol validé que si le job, la présence des secrets et le dry-run sont confirmés. Une divergence, une annulation ou une étape incomplète ne constitue pas un succès.

### Lancement manuel `apply=true`

L’application réelle n’est autorisée que si toutes les conditions suivantes sont réunies :

1. événement `workflow_dispatch`;
2. `apply=true`;
3. le champ `confirmation` vaut exactement `APPLY-SUPABASE-PRODUCTION`;
4. le workflow est lancé depuis `main` (`refs/heads/main`), jamais depuis une branche de travail;
5. le prévol local et le prévol distant sont tous deux réussis;
6. les secrets de connexion sont détectés comme prêts;
7. le job d’écriture franchit l’Environment GitHub `production` avant toute mutation.

Le job `apply-production` reconstruit ensuite le workspace protégé et revalide le dépôt, le ledger, la cible liée, le lint SQL, l’historique distant et un nouveau `db push --dry-run` **après** la frontière de l’Environment. Aucune écriture ne doit précéder cette revalidation.

Les étapes capables de modifier la production conservent en plus leur garde locale `workflow_dispatch + apply=true + auth`. Ce verrou redondant est intentionnel : retirer la garde d’une étape ne doit pas suffire à la rendre exécutable ailleurs.

### Frontière humaine de l’Environment `production`

Le rattachement `environment: production` permet à GitHub d’appliquer les protections configurées pour cet Environment, notamment des reviewers requis lorsque le plan et les réglages du dépôt le permettent.

**Le YAML ne peut pas prouver à lui seul qu’un reviewer obligatoire est configuré dans les réglages GitHub.** Tant que ce réglage n’a pas été vérifié côté dépôt, ne pas présenter l’Environment comme une approbation humaine garantie. La confirmation textuelle `APPLY-SUPABASE-PRODUCTION` reste donc obligatoire même si une règle de reviewer est ensuite ajoutée.

Principe SINJIRA : l’humain garde la décision finale avant toute écriture sensible. Aucun automatisme, agent ou tâche récurrente ne doit transformer un prévol vert en application automatique.

La production n’est considérée synchronisée que lorsque le résumé final affiche exactement :

`✅ APPLIQUÉ ET VÉRIFIÉ`

Un run nommé `APPLICATION DEMANDÉE` n’est **pas** une preuve d’application réussie. En cas d’échec ou de synchronisation partielle, arrêter la procédure et diagnostiquer la première étape en échec.

## Rollout ciblé d’un module sensible

Un rollout ciblé validé (par exemple Coffre des consciences, Emploi ou Mon IA) peut être appliqué séparément si son contrat impose une migration précise et un périmètre plus étroit que le workflow générique.

Dans ce cas :

1. CI du lot entièrement verte;
2. fusion sur `main` avant écriture production;
3. baseline distante relue immédiatement avant l’application;
4. migration(s) appliquée(s) une par une avec nom et SQL exacts;
5. uniquement les Edge Functions explicitement autorisées sont déployées;
6. vérifications SQL/Edge/advisors post-déploiement;
7. **réconciliation immédiate du ledger** avec les versions distantes réellement générées avant toute future synchronisation générique.

Ne jamais substituer à cette procédure un `db push --include-all`, `supabase migration repair`, `supabase db reset --linked` ou un déploiement global d’Edge Functions non borné.

**Interdiction renforcée sur la CLI Edge :** ne jamais ajouter `--prune` ni `--no-verify-jwt` à une commande de synchronisation production. L'option `--prune` supprimerait les fonctions distantes absentes du workspace temporaire : or `security-context`, `nova-civic-poll`, `get-document-url`, `send-game-report` et `life-story-delivery` en sont volontairement exclues jusqu'à leur revue individuelle. Chaque nouvelle fonction `verify_jwt=false` doit également être examinée et expressément autorisée avant toute publication.

Le constructeur ne peut effacer qu'un workspace CI à `.prod-workspace/supabase` ou une copie de test éphémère et isolée réservée au validateur du ledger. Les mises à jour des fonctions exclues doivent suivre une procédure **par slug**, avec revue de leurs contrôles d'authentification, tests négatifs, plan de retour arrière et vérification des versions distantes, et non un déploiement global implicite.

## SINJIRA™ — prévol SQL Storage AAL2 en lecture seule

Avant de soumettre à approbation la migration ciblée des quatre politiques
Storage AAL2, exécuter en **lecture seule** la requête versionnée
`scripts/sql/sinjira_character_photo_aal2_preflight_read_only.sql` via
Supabase SQL Editor ou un exécuteur SQL autorisé. Elle n'exécute que
`WITH ... SELECT`, ne modifie aucun utilisateur, objet ni schéma et n'expose
aucune donnée personnelle. L'exécution est volontaire : le workflow CI
sur pull request valide uniquement le **contrat** de cette requête hors réseau.

Les indicateurs attendus sont `owner_rules_valid=7`,
`private_buckets=2`, `storage_rls_active=true` et
`existing_new_policies=0`. Un résultat `READY_FOR_REVIEW`
signifie seulement que ces quatre prérequis du SQL versionné sont
**actuellement** réunis ; un résultat `BLOCKED` interdit l'application
jusqu'à investigation. Les conditions peuvent changer entre ce relevé et
la migration : relancer les vérifications **immédiatement avant** toute
application. Le nombre `current_photo_objects` est indicatif, jamais une
preuve d'autorisation d'accès.

**Relevé READ-ONLY du 12 novembre 2026 :**
`owner_rules_valid=7`, `private_buckets=2`,
`storage_rls_active=true`, `existing_new_policies=0`,
`current_photo_objects=0`, `READY_FOR_REVIEW`. Ce relevé
**ne vaut ni déploiement, ni permission de déployer**, et ne remplace pas
la migration enregistrée et les essais réels AAL1 refusé / AAL2
propriétaire autorisé. Ne pas appliquer le lot général des migrations
en attente pour cette correction isolée.

Le test `scripts/test_sinjira_photo_aal2_readiness.cjs` compare
les sept expressions SQL propriétaires au fichier de migration et
rejette neuf affaiblissements simulés de la requête. Il s'exécute
dans le prévol Auth sur GitHub, sans accès à la production.

## SINJIRA™ — déploiement ciblé de la seule fonction du Registre

La **PR #988** a durci la validation du chemin des photos dans
`supabase/functions/submit-character-questionnaire/index.ts`.
Une fusion GitHub ne déploie pas automatiquement cette fonction.
La fonction Supabase hébergée reste à vérifier par comparaison de son code
réel avec `main` et de sa configuration `verify_jwt=true`.

**Ne pas utiliser le déploiement générique `apply=true` pour ce seul correctif.**
Le fichier `supabase/production-reviewed-migration-batch.txt` contient
actuellement **17 migrations futures distinctes** (chiffre constaté au
10 novembre 2026) qui seraient candidates à une application globale.
L'activation de tout ce lot n'est pas une étape de recette SMTP/Registre.

La voie GitHub distincte est :

`.github/workflows/sinjira-registry-edge-scoped-deploy.yml`

1. Sur GitHub Actions, ouvrir « SINJIRA — déploiement ciblé Edge Registre »,
   sélectionner **`main`**, et lancer d'abord `apply=false`.
   Ce mode n'utilise aucun secret et n'exécute que les tests locaux.
2. Inspecter les validations GitHub de `main` : le véritable validateur photo
   doit refuser les chemins arbitraires ; l'authentification JWT et AAL2 du
   serveur doivent rester obligatoires. Confirmer la configuration effective
   des reviewers GitHub de l'Environment `production` plutôt que de présumer
   leur existence du seul YAML.
3. Avec autorisation explicite de la personne responsable, lancer manuellement
   depuis **`main`** le même workflow avec `apply=true` et la valeur
   exacte `DEPLOY-SINJIRA-REGISTRY-EDGE`. Le job `deploy` doit franchir
   l'Environment `production` et disposer du secret
   `SUPABASE_ACCESS_TOKEN`. Le checkout utilise **le commit exact
   `github.sha` déjà validé par le job de tests**, jamais la référence
   mouvante `main`, et vérifie `git rev-parse HEAD = GITHUB_SHA`
   après approbation. Il déploie **seulement**
   `submit-character-questionnaire`, sans `--prune`,
   sans `--no-verify-jwt`, sans migration SQL et sans autre fonction.
   Une erreur du job ne doit jamais être interprétée comme un déploiement réussi.
4. Après exécution, vérifier la **nouvelle version réellement déployée**,
   `verify_jwt=true` et **la présence de
   `isCanonicalRegistryPhotoPath(photo_path,user.id)` dans le code hébergé**.
   Le workflow compare aussi la version **ACTIVE** remontée par
   `supabase functions list` avant/après et refuse un déploiement sans
   incrément de version. Ce contrôle détecte un échec de publication silencieux,
   mais **une version supérieure ne prouve pas à elle seule le contenu exécuté**.
   Le job télécharge donc également **uniquement** le source de cette fonction
   dans un dossier temporaire avec `supabase functions download --use-api`,
   compare le `index.ts` au fichier du commit GitHub testé et rejoue les
   tests adversariaux du chemin photo **et des collisions d'INSERT
   PostgreSQL `23505`** sur le code téléchargé. Cette seconde vérification
   doit prouver qu'un refus 409 `ONE_CHARACTER_PER_ACCOUNT` n'est produit
   qu'après lecture d'un dossier persistant du même compte, jamais sur
   une erreur réseau ou un échec de lecture. Une différence
   d'octets, un téléchargement indisponible ou un test négatif font échouer
   le job sans annoncer un déploiement certifié. Le CLI peut éventuellement
   restituer un source reconstitué différent : dans ce cas, faire une
   revue manuelle explicite, plutôt que d'assouplir silencieusement le test.
   Vérifier avec des comptes de test consentants qu'un chemin non canonique est
   refusé en HTTP 400 avant toute écriture, qu'un JWT invalide échoue et que le
   parcours AAL2 + dossier autorisé fonctionne. La seule sortie de
   `supabase functions list` confirme la présence, **pas la parité source**.
5. **Cette voie ne déploie pas les quatre politiques SQL AAL2 des photos**.
   Le SQL est préparé dans
   `scripts/sql/sinjira_character_sources_insert_requires_aal2.sql`
   (nom historique conservé). Il concerne **deux buckets privés** :
   `sinjira-character-sources` et `sinjira-character-submissions`.
   Appliquer les quatre politiques `AS RESTRICTIVE` SELECT, INSERT,
   UPDATE (avec `USING` + `WITH CHECK`) et DELETE **dans une seule
   migration ciblée, revue et enregistrée** ; ne jamais lancer le lot
   global des migrations en attente pour ce seul correctif.
   Vérifier `pg_policies` pour les quatre noms et conditions AAL2,
   puis effectuer des essais AAL1 refusé / AAL2 autorisé pour les quatre
   opérations applicables dans chacun des buckets, uniquement avec des
   comptes et fichiers de test consentis. Les politiques propriétaires
   existantes restent obligatoires. Réconcilier le ledger réel avant
   toute autre synchronisation générique.

Ces validations de déploiement sont distinctes des preuves de réception
SMTP, de consentement/réception Formspree et du parcours TOTP AAL2/Registre
complet requis par l'issue #850. Le taux de 84 % estimés n'augmente pas
sur la seule base d'une CI ou d'une demande de déploiement.

## Secrets GitHub Actions requis

À configurer hors dépôt dans :

`GitHub → Settings → Secrets and variables → Actions`

Secrets de connexion indispensables :
- `SUPABASE_ACCESS_TOKEN`
- `SUPABASE_DB_PASSWORD`

Secrets optionnels :
- `RESEND_API_KEY` — courriels transactionnels;
- `OPENAI_API_KEY` — génération IA optionnelle dans les workflows qui l’autorisent explicitement.

Variable optionnelle :
- `OPENAI_CHARACTER_MODEL`

**Ne jamais écrire la valeur d’un secret dans le dépôt, une issue, un log, une PR, un message de documentation ou une sortie de commande.**

L’absence des secrets de connexion ne doit jamais être contournée par un token commité, un fichier `.env` ajouté au dépôt, une valeur collée dans une commande ou une autre voie d’écriture improvisée.

Le prévol distant utilise ces secrets sous forme d’`env` borné aux étapes qui en ont besoin. Le job d’application réévalue leur présence après la frontière `production`; aucun secret de connexion ne doit être promu au niveau global du workflow ou d’un job entier.

## Ledger de production

Le fichier `supabase/production-migration-ledger.txt` contient les versions déjà appliquées dans `gpvivleexywljowcqkru`.

État hébergé vérifié au **2026-09-07** :

- `186` versions distantes;
- première version : `20260809050252_sinjira_universal_platform`;
- dernière version : `20260906035442_sinjira_v25_device_challenge_continuity_hardening`.

Règles :
- ne jamais modifier rétroactivement une version déjà enregistrée;
- ne jamais supprimer une ancienne ligne du ledger;
- une future migration doit utiliser un timestamp supérieur au dernier timestamp du ledger;
- après une application réussie en production, ajouter la **version distante réellement créée** au ledger dans la PR/commit suivant avant toute nouvelle migration ou synchronisation générique;
- ne pas supposer que le timestamp d’un fichier local correspond au timestamp distant : pour les rollouts ciblés, Supabase peut enregistrer une autre version.

Le script `scripts/validate_production_migration_ledger.py` vérifie notamment :
- nombre attendu de versions;
- tri et unicité;
- première/dernière version connues;
- suffixe V24.5.54/V25 exact;
- exactitude du workspace protégé;
- absence de DDL dans les marqueurs déjà appliqués;
- transmission des migrations futures;
- contrat de la voie générique unique de production;
- absence de l’ancien workflow générique redondant;
- cohérence de ce runbook avec la baseline du ledger et les garde-fous d’application.

Le workflow `Validation du ledger Supabase production` doit être déclenché lorsqu’un changement touche le runbook, le workflow canonique, l’ancien chemin retiré ou le garde historique, afin qu’une seconde voie d’écriture ou une documentation obsolète ne puisse pas être fusionnée silencieusement.

## Reconstruction d’une base neuve

Pour une base neuve ou une branche de développement, utiliser l’historique fonctionnel complet de `supabase/migrations/`, pas les marqueurs du ledger.

`scripts/validate_production_schema_manifest.py` vérifie que l’historique local recrée toutes les tables actuellement attendues en production.

Les migrations V22 restaurées depuis le registre de production sont intentionnelles : elles fournissent les fondations sécurité/famille/Monde parallèle avant les migrations V24.4.12 qui les durcissent et les convergent vers l’architecture actuelle.

## Vérifications post-déploiement minimales

Après toute application réelle, vérifier :
- le ledger distant et le dry-run final depuis le workspace protégé;
- l’inventaire des Edge Functions attendu;
- `get_sinjira_server_version()` = version plateforme attendue;
- `get_sinjira_runtime_health().ok = true`;
- `fracture_engine_health().ok = true` et version moteur attendue;
- compte propriétaire AbyssTime;
- accès Fracture propriétaire;
- Registre : persistance avant courriel;
- Monde parallèle : adhésion personnage canonique;
- aucun FK public sans index couvrant;
- Performance Advisor sans WARN bloquant;
- Security Advisor : distinguer les frontières métier `SECURITY DEFINER` intentionnelles des vrais risques.

## Avertissement Auth actuel — mots de passe compromis

Au 2026-09-07, le Security Advisor peut encore signaler :

`auth_leaked_password_protection` — **Leaked Password Protection Disabled**.

Ce point reste ouvert tant que la protection n’est pas effectivement activée et vérifiée. La fonctionnalité Supabase correspondante peut nécessiter un plan payant; **ne jamais activer un plan payant sans autorisation explicite**.

Ce réglage est un paramètre du service Auth hébergé : ce n’est pas une migration PostgreSQL et il ne doit pas être simulé par du SQL, une policy RLS ou une modification de `auth.users`.

### Procédure d’activation autorisée après autorisation explicite

1. ouvrir le projet `gpvivleexywljowcqkru`;
2. ouvrir les réglages Authentication/Auth du fournisseur Email;
3. conserver ou renforcer les exigences de mot de passe existantes — ne pas abaisser la longueur minimale de `12` utilisée par SINJIRA;
4. activer la protection contre les mots de passe compromis si le plan et l’autorisation le permettent;
5. enregistrer le réglage;
6. rouvrir Security Advisor;
7. confirmer que `auth_leaked_password_protection` / `Leaked Password Protection Disabled` n’apparaît plus.

Ne pas contourner une limitation de plan par une implémentation maison non auditée dans le client.

### Critère de fermeture

Ce point n’est fermé que lorsque **les deux** conditions sont vraies :

- le Dashboard indique la protection activée;
- une nouvelle lecture du Security Advisor ne contient plus `auth_leaked_password_protection`.

Ne jamais consigner de mot de passe, token ou secret utilisé pendant la vérification.

## MFA globale

Ne pas imposer une MFA globale avant validation complète du parcours d’enrôlement/récupération, afin d’éviter de verrouiller des comptes légitimes. Les zones sensibles qui exigent AAL2 (Coffre des consciences, Mon IA, opérations privées correspondantes) conservent leurs propres exigences non désactivables.

## En cas de divergence de migrations

Ne pas utiliser `supabase migration repair`, `supabase db reset --linked`, `db push --include-all` ou modifier `supabase_migrations.schema_migrations` à l’aveugle.

Procédure :
1. arrêter toute application;
2. comparer `supabase migration list --linked` depuis le workspace protégé;
3. lire le registre distant;
4. récupérer les instructions exactes si nécessaire;
5. corriger le ledger ou l’historique de reconstruction dans une PR dédiée;
6. repasser toutes les validations avant toute écriture.

### Remédiation MAINTAIN PostgreSQL 17 (27 novembre 2026)

La migration `20261127230813_sinjira_pg17_maintain_least_privilege.sql` a été générée par le CLI et répétée sur une pile locale (24 assertions pgTAP réussies). Son empreinte de blob a été ajoutée au manifeste des migrations futures; le ledger historique reste inchangé. Le lot générique contient désormais 18 migrations futures par rapport à ce ledger, dont 17 autres migrations : ne pas lancer une synchronisation globale dans le seul but de retirer MAINTAIN. La présence au manifeste atteste la vérification technique du fichier, pas une approbation humaine ni son application distante. Avant toute remédiation en production, vérifier l'historique distant, l'ordre des migrations, les sauvegardes et les droits de propriétaire, puis obtenir une revue et une autorisation de déploiement ciblé. Vérifier les ACL effectives et par défaut après application; ne pas modifier les ACL du rôle géré supabase_admin sans intervention autorisée de l'hébergeur.

### Confidentialité des diagnostics privilégiés

Les sorties standard et d'erreur des commandes de lint SQL, d'inventaire des fonctions, de liste des migrations et de simulation sont confinées à des fichiers temporaires du runner. Seuls les résultats synthétiques sont inscrits dans les résumés publics; les codes d'échec restent bloquants. Les fichiers temporaires sont nettoyés en fin de job, même en cas d'échec. Pour diagnostiquer un échec, utiliser un canal administratif privé autorisé, sans republier les sorties SQL brutes. Cette mesure ne supprime pas les anciens journaux ou artefacts et ne garantit pas l'absence de données sensibles dans les autres commandes.

Les trois récupérations d'historique distant, la commande d'application SQL et le déploiement Edge confinent aussi stdout et stderr dans des fichiers temporaires. Les redirections doivent correspondre à des lignes de commande exactes, sans neutralisation du statut d'échec. Les pièges EXIT nettoient les journaux de récupération et l'étape always() nettoie les journaux d'application. Les anciens journaux restent à examiner; ces contrôles ne garantissent pas la confidentialité de toutes les autres commandes. La migration de liaison Auth du coffre doit être appliquée et déployée de façon coordonnée après réconciliation de l'historique, sans réouvrir les RPC historiques.

### Preuve renforcée de non-régression MAINTAIN

Audit distant en lecture seule du 28 novembre 2026 : 136 tables public, 15 private, aucune RLS désactivée parmi les tables ordinaires/partitionnées, toutes détenues par postgres; 52 tables avec MAINTAIN effectif pour anon, 73 pour authenticated, 136 pour service_role. Aucun autre type de relation parmi les tables partitionnées, matérialisées ou étrangères dans ce périmètre. Les deux premiers décomptes peuvent se chevaucher. La migration de remédiation n'est pas encore appliquée en production. La répétition locale ajoute neuf assertions aux quatre existantes, crée des permissions excessives synthétiques dans les deux schémas et rejoue le fichier canonique exact dans une transaction annulée. Les ACL de table et ACL par défaut non ciblées, les grantors, délégations, permissions service/owner et droits par colonne sont contrôlés. Les effets réels de production et la réconciliation historique restent à valider; ne pas synchroniser globalement pour contourner le blocage.

La répétition des assertions compare aussi l'ensemble des ACL par colonne et vérifie explicitement les valeurs par défaut sur les deux schémas. Les vues temporaires résolvent les OID via pg_roles et pg_namespace, sans constante regrole dans leur définition. Les deux échecs initiaux de CI provenaient de cette restriction PostgreSQL; le fichier de migration canonique demeure inchangé. La validation du nouveau commit reste obligatoire.

Le conteneur isolé pgTAP ne monte pas les migrations à côté du fichier de test. La répétition contient donc le texte canonique exact entre deux marqueurs uniques, et `scripts/validate_maintain_exact_replay.py` impose l'identité octet pour octet avec le fichier original et son SHA-256 fixé. Huit mutations négatives contrôlent les divergences, les marqueurs, le plan et l'annulation de la transaction. Le workflow dédié déclenche cette vérification avant les tests SQL locaux. Les 13 assertions restent obligatoires, aucune modification du fichier canonique ni de la production.

### Statuts CI bloquants et preuve réelle de succès

Le prévol distant doit désormais se terminer en échec (code 67) si le job, les identifiants requis ou le dry-run ne sont pas confirmés. Le job d'application dépend toujours du succès des deux prévols. Le résumé final exige le succès du job, l'authentification prête et les deux preuves finales (inventaire et dry-run); sinon il renvoie 68. Une intention manuelle invalide reste refusée. Les statuts GitHub sont transmis au shell par variables d'environnement, sans interpolation directe. Les tests exécutent les deux véritables blocs Bash avec des états synthétiques, sans secret ni accès distant, et vérifient leurs codes de retour ainsi que l'absence d'un message de succès en cas d'échec. Un prévol positif ne constitue pas une autorisation de déploiement. Aucun changement des credentials, de l'historique distant ou de la migration MAINTAIN.

Les 16 étapes Bash qui reçoivent des identifiants de connexion ou de service démarrent désormais avec `umask 077` après le mode strict, avant les commandes CLI. Ce masque restreint les droits de création des fichiers nouveaux, mais ne corrige pas les permissions de fichiers préexistants et ne protège pas contre un processus exécuté sous le même compte. Les deux nettoyages de diagnostics doivent rester inconditionnels et placés après les opérations privilégiées, avant les résumés. Vingt mutations vérifient ces frontières. Le cloisonnement réel des secrets et les règles de branches/environments restent des paramètres administratifs GitHub à contrôler séparément; le code seul ne prouve pas leur activation.

### Inventaire Edge distant exact

Les deux contrôles avant/après déploiement remplacent la recherche partielle dans la table CLI par une lecture GET de l'API Management officielle (`/v1/projects/{ref}/functions`), projet fixé, TLS vérifié, sans proxy ni redirection et sans journaliser les données brutes. Les 26 fonctions canoniques sont comparées par slug exact, statut ACTIVE et booléen verify_jwt conforme au TOML source, y compris les cinq fonctions isolées du déploiement global. Une fonction inconnue, manquante, inactive, une divergence JWT ou un inventaire ambigu bloque la voie générale. Les six fonctions historiques sont comptées séparément; leur présence ne prouve pas qu'elles sont neutralisées. Audit ponctuel du 28 novembre 2026 : 32 fonctions distantes actives, 25 canoniques présentes, une canonique absente, une hors inventaire, six historiques, aucune divergence JWT parmi les canoniques présentes. Aucun contenu de fonction distante inspecté ni modifié dans ce lot. Les vérifications locales sont synthétiques; le nouvel appel API depuis le runner authentifié reste à vérifier lors d'un prévol manuel autorisé. Le blocage existant de l'historique reste en vigueur. Ne pas supprimer automatiquement les fonctions divergentes.

Audit source complémentaire du 28 novembre 2026 : les six fonctions historiques et la fonction hors inventaire sont chacune constituées d'un seul fichier renvoyant inconditionnellement HTTP 410 avec Cache-Control no-store, sans opération applicative. Les sept ont verify_jwt=true. Les six historiques sont maintenant contrôlées par version et empreinte de bundle déclarées par le fournisseur, statut et JWT ; cinq scénarios synthétiques refusent leurs changements. Il ne s'agit pas d'une attestation indépendante du bundle exécuté ni d'un test HTTP réel. La fonction hors inventaire reste bloquante et ne devient pas autorisée par son seul statut de stub. Son retrait administratif doit faire l'objet d'une revue des dépendances et d'une approbation distincte. Les deux autotests locaux sont obligatoires dans leurs jobs respectifs, avant les identifiants. Aucun changement distant effectué.

### Revalidation Edge après approbation

Une troisième lecture stricte de l'inventaire Edge est obligatoire après la frontière d'environnement production, en dernière commande de la revalidation (après historique, lint et dry-run), avant toute écriture SQL, modification de secrets ou déploiement. Elle utilise le même auditeur sans données brutes dans les journaux. Les tests couvrent les trois frontières, le masquage d'échec, la substitution par une recherche partielle, le déplacement du contrôle et sa désactivation. Les divergences bloquent la suite; ce contrôle réduit la fenêtre de changement entre prévol et application sans rendre les opérations distantes atomiques ni éliminer les changements concurrents externes. Aucun déploiement de production dans ce lot; le prévol authentifié et la réconciliation restent nécessaires.


## SINJIRA — séparation des privilèges du catalogue des romans

Le prévol versionné `scripts/sql/sinjira_novel_catalog_acl_preflight_read_only.sql`
est un contrôle de métadonnées SQL sans écriture, sans URL signée, sans lecture
du fichier et sans retour de valeurs des colonnes privées. Il vérifie les droits
effectifs des rôles anon et authenticated, y compris les droits hérités, et
conserve les droits nécessaires de service_role. Le verdict BLOCKED interdit
de considérer la séparation comme qualifiée; READY_FOR_REVIEW ne prouve pas
les droits réels via les vues, RPC, Storage ou PostgREST.

Le 25 décembre 2026, la lecture publique du catalogue est autorisée par RLS
pour les statuts announced/published. Le droit SELECT au niveau de la table
permet néanmoins de lire les colonnes privées (références du compartiment,
chemin de l'objet, empreinte déclarée). Ne pas confondre cette exposition
de métadonnées avec une preuve d'accès public aux octets du roman.

Plan de remédiation (non appliqué) :
1. Inventorier toutes les requêtes clientes, vues et RPC, notamment les SELECT *
   et les fonctions historiques. Les trois clients inspectés
   sinjira-reader.js, sinjira-reads-v24-4-61.js et sinjira-liseuse-v26.js
   utilisent des projections explicites compatibles avec la séparation.
2. Préparer une migration ciblée et testée hors production : retirer SELECT
   au niveau table pour les rôles clients et tous les héritages pertinents,
   supprimer tout grant de colonne privé résiduel, puis accorder SELECT
   uniquement sur les 18 colonnes de catalogue existantes listées dans le
   prévol. Ne pas élargir les droits d'écriture, conserver RLS et service_role.
   Toute nouvelle colonne doit faire l'objet d'une revue explicite.
3. Tester les accès anon et authenticated aux projections légitimes, le refus
   des trois colonnes privées et de SELECT *, et les accès du serveur.
   Examiner les vues et RPC pouvant contourner les privilèges directs.
4. Après CI verte et autorisation de production, appliquer uniquement la
   migration revue selon la procédure ciblée, réconcilier le ledger, relancer
   le prévol et tester les parcours réels avec données et comptes de test.
5. Séparément, synchroniser get-novel-file-url et ses dépendances partagées
   selon la procédure de déploiement ciblé. Vérifier le JWT, la parité exacte
   du code, les refus sur erreurs de droits et bucket non privé, et l'absence
   de lien signé pour les utilisateurs non autorisés. Le cadeau du Nouvel An
   reste distinct du roman intégral privé.

Ne pas déployer le lot global pour cette seule correction, modifier le statut
du roman, rendre le bucket public, ou publier un fichier/chemin privé.

### Candidat ACL et recette PostgreSQL isolée

Le candidat `scripts/sql/sinjira_novel_catalog_acl_candidate.sql` reste hors
`supabase/migrations` : il ne peut pas être appliqué automatiquement par le
lot de production. Son instruction DO vérifie le schéma exact, RLS, les droits
clients et serveur, retire les droits SELECT directs trop larges, puis
accorde les seules colonnes de catalogue. Un droit hérité résiduel fait
échouer la transaction plutôt que de révoquer un rôle partagé implicitement.
Le verrou exclusif exige une fenêtre contrôlée lors d'une éventuelle application.
Le test `scripts/sql/test_sinjira_novel_catalog_acl_candidate.sql` utilise
uniquement des rôles et lignes fictifs dans PostgreSQL local : double exécution,
refus des trois colonnes privées et de SELECT *, RLS et accès serveur.
Le workflow `sinjira-novel-catalog-acl.yml` ne possède aucun secret production.
Une recette locale réussie ne remplace ni l'inventaire exhaustif des consommateurs,
ni les tests PostgREST réels, ni la migration approuvée et son inscription au ledger.
Le candidat ne modifie aucun statut de publication ni aucun document.

### Application ciblée effective — 25 décembre 2026 (Québec)

Autorisation explicite de la personne responsable limitée aux privilèges du
catalogue. Prévol immédiat : 6 droits SELECT privés excessifs, 36 droits
catalogue, 2 SELECT table, 0 rôle client en écriture, 3 droits serveur,
21 colonnes, RLS active. Aucun verrou de relation observé lors du prévol.
Le lot SQL atomique, blob Git `f21591a0a4be093ded717e76f3c1cbeb92535290`,
a été appliqué seul par le service de migrations de Supabase, sans modifier
le stockage ni le statut du roman. Version distante effectivement attribuée :
`20261226032452 sinjira_novel_catalog_acl_column_boundary` (UTC).
L'historique SQL distant contient une seule instruction, identique au candidat
versionné après trim des espaces de bord. Aucune valeur privée publiée.

Postconditions réelles : 0 droits SELECT privés, 36 droits catalogue,
0 SELECT table, 0 rôle client écriture, 3 droits serveur, 21 colonnes,
RLS active, verdict READY_FOR_REVIEW. Une ligne roman prête en stockage
privé avant/après, aucune ligne liée à un bucket public. Les essais SQL sous
anon et authenticated conservent la visibilité du Livre I, refusent les trois
colonnes privées et SELECT *, et autorisent les 18 colonnes publiques.
service_role conserve l'accès aux trois colonnes privées.
Recette versionnée : `scripts/sql/sinjira_novel_catalog_acl_verify_roles_read_only.sql`.
Elle ne retourne aucune valeur privée, ne crée aucune URL et ne modifie
aucune donnée persistante. Les essais JWT/PostgREST de bout en bout restent
distincts. L'Edge get-novel-file-url n'a pas été déployée.

**Réconciliation du ledger : BLOQUÉE pour le déploiement générique.**
Avant cette migration, l'historique distant contenait 198 versions,
dont les 186 entrées du ledger et 12 entrées supplémentaires. Après
application ciblée : 199 versions, dont 13 non inscrites au ledger canonique.
La version ci-dessus est enregistrée ici comme preuve ciblée, pas comme
autorisation d'appliquer le lot général. Ne pas simplement ajouter le nouveau
timestamp au ledger : le builder actuel utilise un cutoff chronologique et
des migrations futures revues antérieures à ce timestamp restent en attente
ou portent une version distante différente. Réconcilier les 12 versions
préexistantes, les correspondances du lot revu et la logique du workspace
par une PR dédiée, avec vérification des sources réelles et tests.
Ne pas utiliser migration repair, db push global ou réappliquer le candidat
pour contourner cette divergence. La correction des privilèges est effective,
mais la qualification API et la réconciliation canonique restent ouvertes.

### Réconciliation — preuve de correspondance du SQL distant (26 décembre 2026)

L'inventaire `supabase/production-migration-reconciliation-evidence.json`
consigne les 13 versions distantes supplémentaires et la classification
des 19 migrations du lot revu. Il est une **preuve de revue**, pas une
entrée du builder ni une autorisation de déploiement.

Sur les 19 migrations, six ont été comparées au texte réellement enregistré
dans `supabase_migrations.schema_migrations`, après vérification des blobs
Git du lot revu. Les six correspondent exactement après suppression des
seuls espaces de bord : une même version et cinq versions distantes
différentes. Ne pas les rejouer. La comparaison prouve le SQL enregistré,
pas l'absence de modifications ultérieures du schéma.

Les 13 autres entrées du lot n'ont pas de correspondance de nom dans
l'historique distant. Ce constat ne démontre pas que leurs effets sont
absents. Les sept autres versions distantes supplémentaires comprennent
la migration ACL déjà vérifiée et six versions historiques nécessitant
une revue de leurs sources et effets (dont les deux opérations temporaires
de stockage). Comparer les effets et les dépendances avant de décider
quelles migrations restent nécessaires. Ne pas rejouer les politiques
temporaires d'upload. Vérifier le schéma effectif, puis préparer des
migrations restantes explicitement revues dans un ordre compatible avec
l'historique réel. Conserver les sources historiques et leurs empreintes.

Le ledger canonique de 186 lignes et le lot revu de 19 lignes restent
inchangés : le prévol générique doit continuer à refuser les divergences.
Aucune écriture distante effectuée pendant cette réconciliation.

### Prévol et postvol MAINTAIN — 26 décembre 2026

Le candidat canonique `20261127230813_sinjira_pg17_maintain_least_privilege.sql`
reste inchangé (blob Git `b2a1c462ade35d0f5e5be66fc10fef6130224439`).
La sonde `scripts/sql/sinjira_pg17_maintain_prepostflight_read_only.sql`
a été exécutée en lecture seule : PostgreSQL 17.6, 151 tables applicatives,
73 tables distinctes concernées (52 pour anon, 73 pour authenticated),
aucune RLS désactivée, aucun propriétaire inattendu, aucun droit par défaut
global ciblé et deux droits par défaut ciblés au niveau schéma.

Cette sonde retourne uniquement des compteurs et des empreintes SHA-256
de métadonnées ordonnées : périmètre et état RLS, ACL de table et par défaut
hors retraits prévus, ACL de colonne, politiques RLS, droits effectifs
non-MAINTAIN des trois rôles et MAINTAIN du serveur. Les sept catégories
ont produit une empreinte lors de la mesure initiale. Aucune ligne
applicative ni définition individuelle n'est retournée. Les empreintes
sont propres à cette base et ne doivent pas être comparées entre instances.

Avant toute écriture : autorisation explicite distincte, sauvegarde
restaurable confirmée, prévol immédiat, vérification du blob canonique
et fenêtre contrôlée. Conserver les résultats avant/après dans le canal
administratif privé. Appliquer uniquement le candidat approuvé, sans lot
générique, puis exiger zéro MAINTAIN effectif pour les deux rôles clients,
zéro droit par défaut ciblé, mêmes compteurs et empreintes protégés,
et vérifier les accès applicatifs réels. En cas de divergence, interrompre
les autres déploiements et analyser la cause; ne pas restaurer aveuglément
des droits excessifs. Cette sonde ne prouve pas l'absence de changements
transitoires ou concurrents entre les mesures et ne remplace pas les
tests de bout en bout. Le ledger générique reste bloqué.

### Réconciliation du module En direct — 26 décembre 2026

Les huit migrations V25 En direct du lot revu (20260908120000 à
20260908150000) ont été examinées. La sonde en lecture seule
`scripts/sql/sinjira_live_social_schema_reconciliation_read_only.sql`
confirme l'absence des cinq tables attendues, des fonctions préfixées
social_live_ et du garde de contenu nommé, des quatre politiques Realtime
ciblées et des deux contraintes réseau acceptant live. Ces constats ne
prouvent pas l'absence de toutes les modifications indirectes.

Le lot local de 19 migrations a maintenant fait l'objet d'un premier
classement : six correspondances SQL exactes à ne pas rejouer, une migration
de repères lecteur dont les effets principaux existent sous d'autres versions,
et douze entrées dont les objets ou corrections attendus sont absents ou
incomplets (huit En direct, position de lecture, Voyage, MAINTAIN, coffre).
Ce classement ne constitue pas un ledger réconcilié ni un ordre de déploiement.
Conserver En direct non qualifié en production jusqu'à recette du lot
dépendant, incluant modération, séparation des cohortes, invitations et
Realtime. Ne pas activer par une migration de fondation seule.
La vérification du 26 décembre confirme aussi les sept empreintes protégées
MAINTAIN inchangées; la sauvegarde restaurable n'a pas pu être confirmée
avec les outils disponibles. La correction réelle demeure bloquée par
cette condition et son autorisation distincte.

### Historique distant — six versions supplémentaires examinées (26 décembre 2026)

La sonde `scripts/sql/sinjira_historical_migrations_reconciliation_read_only.sql`
a été exécutée en lecture seule, chacune de ses trois requêtes séparément.
Les six versions historiques restantes existent, chacune avec une instruction
enregistrée et une empreinte SHA-256 calculable sur son texte exact. Conserver
ces preuves dans le dossier administratif privé; ne pas copier le SQL historique
brut dans un dépôt public car il peut contenir des références de stockage privé.

Les deux opérations d'upload temporaire du Livre I forment un couple
création/suppression de politique. La politique temporaire est absente et
aucune politique INSERT/ALL pour anon ou PUBLIC n'a été trouvée sur
storage.objects. Ne jamais rejouer ce couple. Le Livre I reste prêt dans
un compartiment privé; aucune ligne roman n'est liée à un compartiment public.
Les deux index historiques des repères de lecture sont présents.
Les cinq tables NOVA concernées ont RLS active et aucun SELECT direct
pour anon/authenticated; la RPC de soumission est présente et non exécutable
par ces rôles. Ces contrôles ne valident ni les octets du roman, ni les
parcours applicatifs NOVA, ni les droits indirects de toutes les fonctions.

Le premier examen des 19 migrations locales et des 13 versions distantes
supplémentaires est ainsi documenté. L'équivalence intégrale des sources
historiques, les dépendances et l'ordre des migrations restantes restent
à établir avant modification du ledger canonique. Aucun déploiement général,
rejeu de migration ou modification de données ne découle de cette preuve.

### Lot de synchronisation Edge roman — 26 décembre 2026

La PR #1461 (27/27 workflows, 34/34 scénarios synthétiques) qualifie le
contrôleur et ses deux dépendances partagées sur le commit
`3e992fd9f55c4279564b6dd70aa8248375bba4c5`.
Le manifeste `supabase/novel-edge-release-candidate.json` fixe les trois
blobs Git exacts, la configuration JWT, la version distante observée et
les conditions d'application. Ce document n'est pas un déclencheur de
déploiement. La fonction distante est ACTIVE v3, JWT actif, les trois
sources divergent du candidat.

Avant toute écriture : autorisation distincte de la seule fonction
get-novel-file-url, contrôle immédiat de l'identité du projet, du manifeste
et du bundle distant, sauvegarde privée complète des trois sources
précédentes et vérification de leur intégrité. Le lot ne doit contenir
aucune autre fonction, migration, modification de stockage ou de statut
de publication. Le déploiement ciblé conserve verify_jwt=true.
Après application : comparer le source des trois fichiers au candidat,
contrôler ACTIVE/JWT et inventorier les versions des autres fonctions
avant/après. Une version incrémentée seule ne démontre pas la parité du
code. Qualifier séparément les accès JWT et les droits réels via des comptes
de test autorisés/non autorisés, sans imprimer ni conserver d'URL signée.
En cas d'écart, arrêter les autres déploiements; toute restauration doit
être ciblée et revue, sans réintroduire aveuglément des protections plus
faibles. Le candidat ne publie pas le roman et ne constitue pas le service
de distribution du Nouvel An. La réconciliation du ledger et MAINTAIN
restent des lots indépendants.

### Synchronisation Edge roman effectivement réalisée — 26 décembre 2026

Autorisation explicite reçue pour get-novel-file-url uniquement. PR #1462 :
29/29 workflows avant fusion et 22/22 après fusion sur
`1a0e2b5ed5e685df3c739ef1de6b7f5fd653d471`. Relance WebKit réussie
(job 160704326509), seuils inchangés. Les cinq blobs Git du manifeste
ont été vérifiés immédiatement avant le déploiement. Sauvegarde privée
des trois sources v3, CRC et empreintes SHA-256 vérifiées.

Déploiement ciblé via le service Supabase : v3 vers v4, ACTIVE,
verify_jwt=true. Identité du bundle v4 :
`18a03178c4c0977602529ebe26f55e69d9acf18eb49dd16e158ae833f2ee9cd0`.
Une nouvelle lecture distante a confirmé les trois contenus exacts
du candidat. Inventaire avant/après : 32 fonctions, les 31 autres
identités/version/configuration inchangées. Historique des 199 migrations
identique avant/après. Aucun déploiement général ni migration SQL.

Postvol lecture seule : 0 droit privé client, 36 droits catalogue,
0 SELECT au niveau table, 0 rôle client en écriture, 3 droits serveur,
21 colonnes, RLS active, READY_FOR_REVIEW. Un roman prêt en stockage
privé, aucun roman lié à un bucket public. Aucun document ouvert,
aucune URL signée créée, aucun changement de statut de publication.

La parité du code et les contrôles SQL ne constituent pas une recette
JWT/PostgREST de bout en bout. Les 34 scénarios synthétiques ont réussi
avant déploiement; les essais réels avec comptes autorisés et non
autorisés restent ouverts. Le bundle v3 est conservé hors GitHub,
sans restauration testée. Le lot de distribution du Nouvel An, MAINTAIN,
les en-têtes HTTP et la réconciliation canonique restent distincts.
Ne pas redéployer v4 sans motif ni réappliquer les migrations.

### Coffre des consciences — qualification ciblée du 27 décembre 2026

La sonde lecture seule `scripts/sql/sinjira_vault_binding_prepostflight_read_only.sql`
a été exécutée en production : six RPC historiques exécutables par service_role,
aucune RPC liée à la session Auth, aucune colonne UUID de liaison, zéro EXECUTE
client sur ces RPC, deux tables privées avec RLS, zéro table avec SELECT ou
INSERT/UPDATE/DELETE client détecté. Verdict : LEGACY_STATE_REQUIRES_COORDINATED_ROLLOUT.
La fonction conscience-vault distante est ACTIVE v2, JWT actif; ses trois fichiers
diffèrent du dépôt. Ce relevé ne démontre pas une fuite ni une recette fonctionnelle.

Ne pas déployer le contrôleur GitHub seul : il appelle les six RPC _bound encore
absentes. La migration 20261128082928 (blob 60b5d3456d0861818b83e14002868679435e6513)
révoque les capacités existantes et les droits serveur des six RPC historiques;
elle doit être coordonnée avec la fonction et toutes ses dépendances, dont
_shared/active-aal2-session.ts. Avant intervention : vérifier la sauvegarde
restaurable, inventorier les dépendances et préparer une fenêtre d'intervention
et un plan de restauration testable, obtenir une autorisation spécifique.
Après intervention : exiger BOUND_METADATA_READY_FOR_REVIEW, comparer les
sources Edge et JWT, vérifier les sessions AAL2 valides, révoquées et expirées
avec des comptes de test, sans journaliser de contenu privé. Le verdict de
métadonnées ne démontre ni l'identité des signatures/corps SQL ni la sécurité
de bout en bout. Aucun changement de production n'a été effectué ici.

### Coffre — restauration sélective et périmètre complet du prévol

PR #1475 : 36/36 assertions pgTAP réussies. PR #1476 : restauration
sélective locale des trois tables fictives avec empreintes identiques,
refus d'une session Auth révoquée et lecture après nouvelle session AAL2
(run 52221834336). Requalification 32/32 puis fusion b34f170.
Ce test ne restaure pas un projet Supabase complet ni un backup hébergé.

Le prévol initial ne couvrait que conscience_vault_sessions et
conscience_vault_audit. Le périmètre corrigé inclut explicitement
private.conscience_entries, table de contenu, et le droit TRUNCATE.
Exécution distante en lecture seule : 3/3 tables avec RLS, 0 table
accessible en SELECT ou en écriture client selon les droits examinés,
6 RPC historiques exécutables par service_role, 0 RPC liée et 0 colonne
de liaison. Verdict LEGACY_STATE_REQUIRES_COORDINATED_ROLLOUT.
Le manifeste actualisé épingle ce prévol sans modifier la migration
ni les quatre fichiers Edge. Aucun contenu utilisateur n'a été lu.

Les conditions de sauvegarde restaurable de production, revue du
retour arrière coordonné et autorisation spécifique restent obligatoires.
Ne jamais restaurer aveuglément les sessions ou écraser des données
utilisateur récentes. Aucun changement de production dans ce lot.

## A1 — Relevé de sécurité hébergée du 31 décembre 2026 (lecture seule)

Référence source : main c9b458a21f0cbad72dee22d8882bce3799f618d5.
Projet correspondant à la configuration versionnée : ACTIVE_HEALTHY, PostgreSQL 17.
Les 23 workflows push du commit ont réussi, dont la reconstruction locale.
Cette reconstruction ne prouve pas la restaurabilité d'une sauvegarde hébergée.

| Contrôle de métadonnées SQL | public | private |
| --- | ---: | ---: |
| Tables ordinaires ou partitionnées | 136 | 15 |
| RLS activée | 136 | 15 |
| RLS activée sans politique | 41 | 15 |
| Droit effectif MAINTAIN pour anon | 52 | 0 |
| Droit effectif MAINTAIN pour authenticated | 73 | 0 |

Les décomptes MAINTAIN peuvent se chevaucher. Aucune RLS désactivée dans
ce périmètre. Le nombre de tables sans politique ne représente pas un nombre
de vulnérabilités : l'accès client peut être volontairement interdit.
Le contrôle des politiques métier, des RPC et des vues reste distinct.

Security Advisor : 2 avis, 0 ERROR, 1 WARN (auth_leaked_password_protection),
1 INFO (rls_enabled_no_policy). Le WARN demeure ouvert. Le plan actuel
n'a pas été revérifié ; ne pas déduire sa valeur du relevé de septembre.
Aucune donnée utilisateur, aucun secret, aucune URL signée n'a été lu.
Aucune écriture SQL, migration, modification Auth ou restauration réelle.

### Conditions de clôture

- HIBP : vérifier l'éligibilité actuelle et obtenir une autorisation explicite,
  notamment avant toute dépense. Utiliser uniquement la procédure hébergée
  ciblée existante, puis vérifier le paramètre et la disparition du WARN.
- MAINTAIN : les droits relevés le 28 novembre persistent. Le correctif
  versionné 20261127230813 et son workflow de qualification existent déjà.
  Ne pas créer de migration concurrente ni synchroniser tout le lot futur.
  Exiger prévol exact, réconciliation du ledger, sauvegarde restaurable et
  autorisation de déploiement ciblé avant intervention ; postvol ensuite.
- Sauvegardes : la preuve de reconstruction locale et la répétition
  sélective synthétique du Coffre ne sont pas une preuve de restauration
  de production. Confirmer une sauvegarde privée et tester le retour dans
  un environnement isolé autorisé avant toute intervention destructive.
- Conserver les contrôles d'accès serveur-only ; ne pas ajouter de politique
  permissive pour supprimer un INFO du linter.

Verdict : audit partiel en lecture seule effectué ; **NO_GO pour une
remédiation distante non autorisée** et clôture A1 non acquise. Le contrôle
web de #450 demeure indépendant. Les résultats de ce relevé ne constituent
pas une certification de sécurité générale.
