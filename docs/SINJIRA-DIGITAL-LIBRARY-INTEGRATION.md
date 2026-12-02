# SINJIRA – Digital Library : frontière Web / Android (#1423)

Statut : qualification uniquement. La liseuse spécialisée est distincte de SINJIRA Mobile généraliste. Un seul compte universel, un seul catalogue et une seule autorité serveur pour les droits. Le hub natif V25 reste un sas de navigation sans données privées. Aucun APK, fichier de roman, jeton ni source applicative Android n'est transféré ici.

## Correction Web immédiate
Les lignes sinjira_reader_library sont identifiées par (user_id, novel_id), sans édition. La liseuse intégrale v26 et l'ancien module sinjira-reader-progress-v24-4-61.js ont des chemins d'écriture de progression différents ; ce dernier contient une ancienne logique de démo (83 pages). La présence d'une ligne ne prouve donc ni le format ni l'édition. La collection ne présente plus la démo comme une reprise fondée sur cette ligne. Les valeurs existantes restent intactes, explicitement non attribuées. La correction est limitée à la présentation ; les droits, liens, écritures et confirmations existants restent inchangés.

## Portes du raccordement
- Inventorier les lecteurs et écrivains réels, y compris les modules historiques ; ne pas modifier les migrations appliquées.
- Définir une identité d'édition immuable, démo/intégrale, PDF/EPUB et version de contenu, rattachée au catalogue existant. Pas d'attribution automatique des lignes historiques.
- Préparer la transaction conditionnelle par révision et opération idempotente, en staging seulement. Définir la suppression, le retrait de bibliothèque, la conservation et l'export ; aucune double écriture permanente.
- Vérifier RLS propriétaire, autorisation serveur, MFA selon les règles existantes, révocation, limites, et deux comptes/deux appareils. Ne pas exposer les fichiers privés ni consigner de secrets.
- Le client Android reste sans écriture distante tant que le contrat réel et la migration n'ont pas été qualifiés. La lecture hors ligne d'une intégrale requiert des règles de licence et de stockage chiffré distinctes.
- Compiler le premier APK PDF et qualifier sur appareil, puis EPUB. Aucun lien de téléchargement public ni activation des magasins natifs avant validation.

La PR n'applique aucun changement de schéma, de droits, de publication ni de configuration de production. Le contrôle statique de bibliothèque est étendu ; les tests de navigateur et la qualification du serveur restent à exécuter.

## Durcissement des liens du catalogue — 1er décembre 2026
Les destinations issues du catalogue passent par `safeInternalDestination`, puis par l'échappement HTML. Une démo dont la destination est invalide n'affiche aucun bouton dynamique ; une page de roman invalide revient à l'index des romans. Les liens fixes du Livre I restent inchangés. Les deux références de cache et le contrôle statique sont synchronisés. Aucun changement de droits, de données ni de production.
