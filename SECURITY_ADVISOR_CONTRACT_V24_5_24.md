# SINJIRA™ V24.5.24 — Contrat des findings de sécurité

## Principe

**L’humain avant tout.** Un avertissement automatique ne doit jamais être « corrigé » en ouvrant des données privées, en supprimant une protection utile ou en activant un service payant sans décision humaine explicite.

Cette version ajoute **une migration de convergence de sécurité** détectée par la reconstruction pgTAP. Le ledger Supabase passe à **156 migrations**, dernière version `20260823044507 sinjira_v24_5_24_security_definer_reconstruction_convergence`.

La production était déjà sûre, mais un `db reset` recréait quatre fonctions historiques privilégiées absentes de production et accordait encore des droits client à `project_access_rank(uuid,uuid)`. V24.5.24 rend désormais la reconstruction identique à la production.

## Convergence SECURITY DEFINER

La migration V24.5.24 :

- supprime sans `CASCADE` les reliquats historiques `grant_owner_novel_library()`, `grant_owner_product_entitlement()`, `grant_owner_project_access()` et `spend_sinjira_tokens(integer,text,text,text,uuid)` ;
- conserve `project_access_rank(uuid,uuid)` mais révoque `PUBLIC`, `anon` et `authenticated` ;
- réserve son exécution à `service_role` ;
- n’ajoute aucun nouveau privilège navigateur.

Le choix **sans CASCADE** est volontaire : une dépendance cachée doit faire échouer la reconstruction plutôt que disparaître silencieusement.

## RLS Enabled No Policy

Supabase peut signaler `RLS Enabled No Policy` lorsqu’une table a RLS active mais aucune policy. Pour les tables SINJIRA volontairement scellées des schémas `public` et `private`, cet état est accepté **uniquement** lorsque les rôles navigateur `anon` et `authenticated` n’ont aucun privilège direct `SELECT`, `INSERT`, `UPDATE` ou `DELETE`.

Le contrat pgTAP V24.5.24 vérifie dynamiquement cette condition pour toutes les tables SINJIRA concernées. Il est interdit d’ajouter une policy permissive uniquement pour faire disparaître le linter.

Les tables du schéma `storage` sont gérées par Supabase et ne sont pas incluses dans ce contrat applicatif.

Référence : https://supabase.com/docs/guides/database/database-linter?lint=0008_rls_enabled_no_policy

## SECURITY DEFINER exposé

Aucune fonction `SECURITY DEFINER` du schéma API `public` ne doit être directement exécutable par `anon` ou `authenticated`. Les opérations privilégiées restent derrière des wrappers publics `SECURITY INVOKER`, des fonctions serveur privées ou des schémas internes contrôlés.

Le contrat pgTAP vérifie séparément l’absence d’exposition privilégiée pour `anon` et pour `authenticated`, et affiche les signatures exactes en cas de régression.

## Unused Index

Le finding `unused_index` est une information de performance, pas une instruction automatique de suppression. Un index récent, un index de clé étrangère, un index de sécurité ou un index destiné à un parcours encore peu utilisé peut légitimement avoir zéro lecture observée.

**Aucun index ne doit être supprimé uniquement parce que l’advisor le marque inutilisé.** Toute suppression future exige une analyse de requêtes, des dépendances FK, des contraintes et de la charge réelle.

Référence : https://supabase.com/docs/guides/database/database-linter?lint=0005_unused_index

## Leaked Password Protection

L’advisor signale actuellement `Leaked Password Protection Disabled`. La protection intégrée Supabase utilisant HaveIBeenPwned est liée à une capacité de plan payant. La règle du projet reste : **aucun service payant ne doit être activé sans autorisation explicite**.

Le finding est donc documenté comme risque résiduel accepté sous contrainte Free; il ne doit pas déclencher automatiquement un changement de plan. Les protections gratuites existantes, notamment le minimum de 12 caractères et les parcours MFA/AAL2, restent obligatoires.

Référence : https://supabase.com/docs/guides/auth/password-security#password-strength-and-leaked-password-protection

## Commerce et services externes

Cette convergence n’active aucun paiement, checkout, transporteur, courriel/SMS payant, IA distante payante, publication App Store/Play Store, passkey ou changement DNS.

Les précommandes du Livre I restent des réservations sans engagement financier automatique; les paramètres de vente, paiement, checkout, transport externe et conversion automatique restent désactivés jusqu’à décision explicite.

## GitHub

La protection serveur de la branche `main` reste un prérequis d’infrastructure externe tant que l’action de branch protection/ruleset n’est pas exposée par les outils disponibles. Le workflow de gouvernance du dépôt reste un garde secondaire, mais ne doit pas être présenté comme équivalent à une branch protection GitHub active.

## Durcissement PostgreSQL 17 — privilège MAINTAIN

Le privilège `MAINTAIN` (PG17+) autorise des opérations de maintenance qui ne font pas partie du contrat CRUD navigateur. Les politiques RLS ne constituent pas un contrôle de ce privilège. Référence : https://www.postgresql.org/docs/17/ddl-priv.html.

Le test pgTAP inclut désormais une répétition transactionnelle du retrait ciblé pour les tables ordinaires et partitionnées de `public` et `private`. Il vérifie l'absence de MAINTAIN sur les tables sans politique, une attribution synthétique, la disparition des droits effectifs navigateur après retrait, et l'identité des autres ACL. La transaction est annulée.

**Plan de mise en conformité, non appliqué en production :**
- Générer une migration avec le CLI Supabase sur un environnement isolé PG17, puis exécuter le test et les tests métier/RLS avant revue.
- Retirer uniquement MAINTAIN de PUBLIC, anon et authenticated sur les tables applicatives concernées, sans toucher à service_role ni aux droits CRUD.
- Examiner les ACL par défaut de chaque propriétaire de table dans public/private (y compris les rôles gérés par Supabase); retirer uniquement MAINTAIN des droits par défaut des rôles navigateur, avec le propriétaire autorisé. Ne pas modifier les rôles gérés sans vérifier le support de l'hébergeur.
- Tester la création d'une table par chaque propriétaire concerné dans un environnement isolé et vérifier les privilèges effectifs.
- Après sauvegarde et revue indépendante, appliquer la migration approuvée et refaire l'inventaire des droits effectifs et par défaut. Ne pas rétablir des permissions excessives pour contourner un échec.

Ce test ne remplace pas une migration : aucun changement de droits n'est persistant tant que cette dernière n'est pas appliquée.

### Migration canonique MAINTAIN

Le CLI Supabase a généré `20261127230813_sinjira_pg17_maintain_least_privilege.sql` pendant la répétition CI du lot #1328. Les 24 assertions pgTAP ont réussi sur la pile locale. La migration canonique reprend exactement le blob testé, et le workflow vérifie son SHA-256 avant de reconstruire la pile. Les postconditions sont désormais intégrées à `supabase/tests/postgres17_maintain_postcheck.test.sql`.

**Statut : non appliquée en production.** Ne pas modifier le ledger de production avant confirmation réelle. Les ACL par défaut du rôle géré `supabase_admin` nécessitent une intervention autorisée distincte. Aucun accès à la production ni secret n'est nécessaire au workflow de répétition.

## Frontière des rôles navigateur

Le contrat local vérifie également que `anon` et `authenticated` ne disposent d'aucun attribut direct SUPERUSER, BYPASSRLS, CREATEROLE ou CREATEDB, et qu'ils ne bénéficient pas des privilèges effectifs des propriétaires des tables applicatives de `public` et `private`. Ces assertions complètent les tests RLS et ACL ; elles ne remplacent ni une revue des appartenances aux rôles ni des tests fonctionnels d'isolation. Aucun changement de schéma ou d'autorisation en production n'est nécessaire pour ces contrôles.
