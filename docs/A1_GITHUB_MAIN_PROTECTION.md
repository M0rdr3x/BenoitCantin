# A1 — Protection administrative de main

## Constat du 1er janvier 2027

Dépôt public M0rdr3x/BenoitCantin. Lecture de branches/main au SHA
d1e8aa3e256399a7c96d69ff59ff321bb0abd008 : protected=false.
La liste des rulesets du dépôt était vide au relevé précédent.
Les détails de protection ont retourné 403 et l'endpoint de règles
effectives était inaccessible au connecteur. Ne pas confondre ces
constats avec une preuve exhaustive des droits administratifs.

Les 19 workflows push de ce SHA ont réussi. Les 25 workflows PR de
#1495 ont également réussi. Cela ne constitue pas un verrou serveur.
Le workflow main-governance.yml détecte les pushes sans PR après coup
et avertit lorsque GITHUB_REF_PROTECTED est faux ; il ne bloque pas
un push au niveau GitHub. Aucun changement de réglage n'a été effectué.

## Import préparé le 1er janvier 2027

Le fichier [A1_GITHUB_MAIN_RULESET.json](A1_GITHUB_MAIN_RULESET.json) est un
modèle de ruleset conforme aux champs documentés de GitHub, à importer
dans Settings > Rules > Rulesets > New ruleset > Import a ruleset.
Le modèle est volontairement Disabled : vérifier le contenu et les
droits, puis choisir Active et enregistrer lorsque le propriétaire
est prêt. Aucun import ni activation n'a été réalisé par le connecteur.

Les onze checks ont chacun une occurrence réussie dans les check-runs
de #1497 (head 4a90f97d4363594f1f5e7e9a2a8824b23d83c2bb), avec app
github-actions ID 15368. Main b69795049006c4e879c2deaa54c74852298be47c
a réussi 22/22 workflows push. Le modèle cible uniquement refs/heads/main,
sans bypass, exige PR, checks à jour, résolution des conversations,
et interdit suppression et force push. Il conserve les trois méthodes
de fusion actuellement autorisées par le dépôt. Il exige zéro
approbation indépendante par défaut, faute de second mainteneur
confirmé : si un réviseur habilité est disponible, configurer au moins
une approbation et l'approbation du dernier push. Ce choix n'est pas
une certification de revue indépendante.

Le JSON a été construit à partir des champs API documentés et des
check-runs observés, mais son import dans l'interface n'a pas été
testé. Si l'interface refuse un champ, utiliser la configuration
manuelle ci-dessous sans affaiblir les règles. Après activation,
effectuer la recette de fermeture ; ne pas assimiler un modèle à
une règle effective. Référence import : https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/managing-rulesets-for-a-repository#importing-a-ruleset

## Configuration propriétaire recommandée

Dans [Settings > Rules > Rulesets](https://github.com/M0rdr3x/BenoitCantin/settings/rules),
créer un ruleset de branche ciblant uniquement main. Vérifier les
règles déjà effectives et les droits avant activation ; ne pas modifier
la visibilité du dépôt, le forfait, les secrets ou la source Pages.

- Nom : A1 — Protection main.
- Enforcement : Active.
- Cible : main, pas les branches de travail ou de staging.
- Restrict deletions et Block force pushes : activés.
- Require a pull request before merging : activé.
- Require status checks to pass : activé, avec branche à jour.
- Aucun bypass permanent pour un robot ou une intégration.
- Exiger une approbation indépendante et invalider les anciennes
  approbations après modification si un second mainteneur habilité
  est disponible. Ne pas prétendre à une revue indépendante si le
  propriétaire est seul ; dans ce cas documenter le risque résiduel
  et ne pas exiger un approbateur inexistant.
- Ne pas imposer un historique linéaire sans adapter préalablement
  le mode de fusion actuellement utilisé.

## Contrôles obligatoires à sélectionner

Les noms ci-dessous ont été observés dans les check-runs du head
93f15e53f215f91de88187aefaf6dd469919b9b8 de #1495, tous issus de
github-actions et réussis. Ils sont chacun uniques dans ce relevé.
Leurs workflows PR ciblent main sans filtre de fichiers. Sélectionner
la source GitHub Actions si proposée, et revérifier les noms dans
l'interface au moment d'activer le ruleset.

| Check exact | Workflow |
| --- | --- |
| no-committed-secrets | sinjira-secret-guard.yml |
| Refuser les secrets même retirés avant la revue | sinjira-pr-history-secrets.yml |
| Refuser la publication des fichiers techniques et privés | isolated-web-publication-security.yml |
| Auto-test de la frontière HTTP | publication-boundary-watch.yml |
| Contrat sécurité validation site | validate-site.yml |
| Contrat sécurité CI navigateur | e2e-site.yml |
| Navigation chromium | e2e-site.yml |
| Navigation firefox | e2e-site.yml |
| Navigation webkit | e2e-site.yml |
| Lighthouse mobile Chromium | e2e-site.yml |

Ne pas ajouter le check générique validate : il apparaît plusieurs
fois dans le même relevé. Le job de validation centrale est renommé
`Validation centrale A1 du site` (identifiant YAML validate conservé).
Après qualification et fusion de cette modification, vérifier que ce
nouveau nom apparaît une seule fois dans les check-runs d'une PR prête
à fusionner, puis l'ajouter comme onzième check obligatoire. Ne pas
remplacer un contrôle déjà requis sans vérifier la règle effective.
La validation centrale complète reste obligatoire dans la recette
opérateur, même avant activation administrative. Ne pas sélectionner les jobs live de surveillance, les
workflows filtrés par chemins, ni le job de gouvernance post-push :
ils ne s'exécutent pas sur toute PR prête à fusionner. Les contrôles
spécialisés applicables restent à vérifier pour chaque changement.
Ne pas activer merge queue sans qualification des triggers merge_group.

Références GitHub :
- https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository
- https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches
- https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks

## Recette de fermeture

1. Relever le ruleset actif, la cible, les checks et les bypass depuis
   l'interface administrative ; ne jamais y joindre un jeton.
2. Vérifier protected=true et les règles effectives par une lecture
   autorisée. Un simple booléen ne prouve pas le détail des règles.
3. Utiliser une PR de qualification non destructive : constater
   l'impossibilité de fusionner tant que les checks requis sont en
   attente, puis la possibilité après leur réussite. Ne pas provoquer
   un push direct, un force push ou une suppression de main pour tester.
4. Conserver les preuves dans #450 ; si un check reste bloqué par un
   filtre ou une ambiguïté, corriger son contrat via une PR autorisée,
   sans désactiver silencieusement la protection.
5. Vérifier de nouveau les accès de production et la procédure de
   publication séparée. Ne pas considérer cette configuration comme
   une autorisation de déployer.

Verdict initial : NON PROUVÉ, action administrative propriétaire requise.
