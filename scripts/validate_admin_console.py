#!/usr/bin/env python3
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
ADMIN=ROOT/'admin'/'sinjira'/'index.html'
V18=ROOT/'assets'/'js'/'sinjira-admin-v18.js'
HEALTH=ROOT/'assets'/'js'/'v24-admin-health.js'

REQUIRED_TABS=[
 'projects','documents','players','access','playtests','reports','reader-comments',
 'fan-characters','character-bible','canon-sinjira','analytics','extensions',
 'system-health','audit-log','social-moderation'
]


def main()->int:
 errors=[]
 if not ADMIN.exists(): errors.append('Route lowercase /admin/sinjira/ absente.')
 if not V18.exists(): errors.append('Module sinjira-admin-v18.js absent.')
 if not HEALTH.exists(): errors.append('Diagnostic v24-admin-health.js absent.')
 if errors:
  for e in errors: print('- '+e)
  return 1
 html=ADMIN.read_text('utf-8',errors='ignore')
 v18=V18.read_text('utf-8',errors='ignore')
 health=HEALTH.read_text('utf-8',errors='ignore')
 for tab in REQUIRED_TABS:
  if f'data-admin-tab="{tab}"' not in html: errors.append(f'Onglet admin absent: {tab}')
  if f'data-admin-panel="{tab}"' not in html: errors.append(f'Panneau admin absent: {tab}')
 if "import './v24-admin-health.js'" not in v18:
  errors.append('Le module admin principal ne charge pas le diagnostic V24 avancé.')
 for rpc in ['get_sinjira_server_version','get_sinjira_runtime_health','ensure_sinjira_owner_character','has_sinjira_product','fracture_engine_health']:
  if rpc not in health: errors.append(f'Diagnostic admin incomplet, RPC absente: {rpc}')
 if 'Identifiant du projet' not in health:
  errors.append("L'interface admin n'applique plus le libellé 'Identifiant du projet'.")
 if 'Fracture du Réseau-Mère' not in health:
  errors.append("L'identifiant visible officiel de Fracture n'est plus normalisé.")
 # Associations vérifiées sans ouvrir de session.
 ids=re.findall(r'\bid="([^"]+)"',html)
 if len(ids)!=len(set(ids)): errors.append('Identifiants HTML dupliqués.')
 labels=re.findall(r'<label for="([^"]+)"[^>]*>',html)
 if len(labels)<40 or any(ids.count(label)!=1 for label in labels):
  errors.append('Associations des libellés de formulaire incomplètes.')
 for tab in REQUIRED_TABS:
  if f'id="admin-tab-{tab}" aria-controls="admin-panel-{tab}"' not in html:
   errors.append(f'Commande non reliée à son panneau: {tab}')
  if f'id="admin-panel-{tab}" aria-labelledby="admin-tab-{tab}"' not in html:
   errors.append(f'Panneau non nommé: {tab}')
 for marker in ('href="#contenu"','id="contenu" tabindex="-1"','sinjira-admin-console-ux-v1.css?v=1.0.8', 'id="admin-sections" tabindex="-1"', 'href="#admin-sections"', 'sinjira-admin-console.js?v=4.0.15'):
  if marker not in html: errors.append(f'Accessibilité admin: {marker}')
 css=(ROOT/'assets/css/sinjira-admin-console-ux-v1.css').read_text('utf-8')
 if html.count('class="skip-link" href="#contenu"') != 1: errors.append('Lien d’évitement administratif absent ou dupliqué.')
 wrapper=(ROOT/'assets/js/sinjira-admin-console.js').read_text('utf-8')
 for marker in ("slug.type='hidden'", "if(!form.elements.id?.value||!String(slug.value||'').trim())slug.value=projectSlug(name.value)", "import './sinjira-admin-console-core.js?v=4.0.14'"):
  if marker not in wrapper: errors.append(f'Identifiant technique du projet: {marker}')
 core=(ROOT/'assets/js/sinjira-admin-console-core.js').read_text('utf-8')
 for marker in ('canReplaceProjectDraft(f)', 'resetProjectDraft(f,false)', "form.elements.id.value=''", "form.elements.slug.value=''", 'rememberProjectDraft(f)'):
  if marker not in core: errors.append(f'Protection de la saisie projet: {marker}')
 for marker in ('const busyActionLists=new WeakSet()', 'async function confirmListAction(', 'if(busyActionLists.has(box)||!canWriteAdminData())return', 'accepted=await confirmAction()', 'if(accepted!==true){busyActionLists.delete(box);return;}', 'dialog.returnValue===\'confirm\'', 'textContent=question', 'Opération non confirmée. Rechargez la page'):
  if marker not in core: errors.append(f'Protection des décisions administratives: {marker}')
 if core.count('await confirmListAction(box,')!=4: errors.append('Quatre familles de décisions doivent demander confirmation.')
 for marker in ('data-admin-confirmation aria-labelledby="admin-confirmation-title"', 'aria-describedby="admin-confirmation-question"', 'method="dialog"', 'value="cancel" class="btn btn-secondary" autofocus', 'value="confirm"'):
  if marker not in html: errors.append(f'Dialogue de confirmation: {marker}')
 for kind in ('project','document','user','request','playtest'):
  if f'data-admin-filter-for="admin-{kind}-results" hidden' not in html or f'aria-controls="admin-{kind}-results"' not in html:
   errors.append(f'Recherche locale non associée: {kind}')
 for marker in ('data-filter-status','data-filter-sort','data-filter-size','data-filter-prev','data-filter-next'):
  if html.count(marker)!=5: errors.append(f'Commandes locales de liste incomplètes: {marker}')
 if core.count('  applyAdminListFilter(')!=5: errors.append('Cinq listes doivent réappliquer le filtre après chargement.')
 for marker in ('boundAdminFilters=new WeakSet()', 'if(row.hidden!==hidden)row.hidden=hidden', 'terms.every(term=>text.includes(term))', 'clear.disabled=!input.value', 'matches.slice(first,first+perPage)', 'box.append(row)', 'state.index=new Map(', 'state.sortKey!==sort.value', 'state.matchKey!==matchKey', 'new Intl.Collator(', 'loading="lazy" decoding="async"'):
  if marker not in core: errors.append(f'Recherche locale: {marker}')
 for marker in ('captureAccessSelections(box)', 'configureAccessSelections(box,choices,completedUser)', '()=>loadUsers(id)', 'Choisir un projet', 'Choisir un niveau', 'restoreAdminListFocus(box,trigger)', 'doc.activeElement!==doc.body'):
  if marker not in core: errors.append(f'Attribution explicite et focus admin: {marker}')
 for marker in ('watchProjectDraft(f)', "window.addEventListener('beforeunload',warnProjectUnload)", "window.removeEventListener('beforeunload',warnProjectUnload)", 'await requireSinjiraAdmin();startAdminChangeChannel();', "postMessage('change-possible')", 'if(!canWriteAdminData())return;', 'if(!canWriteAdminData()){busyActionLists.delete(box);return;}'):
  if marker not in core: errors.append(f'Continuité administrative: {marker}')
 if 'data-admin-stale-notice role="alert" hidden' not in html: errors.append('Avertissement inter-onglets absent.')
 if core.count('watchAdminDraft(f);')!=3: errors.append('Protection des trois autres formulaires absente.')
 if html.count('data-admin-draft-status role="status"')!=3: errors.append('Indicateurs de saisie non enregistrée incomplets.')
 for marker in ('watchedAdminForms=new Set()', "el.type==='file'?Array.from(el.files||[]", 'navigator.onLine===false', 'Votre saisie est conservée', 'Choisir un projet</option>'):
  if marker not in core: errors.append(f'Protection des brouillons administratifs: {marker}')
 for marker in ('async function performDocumentUpload(', "announce('prepare')", "announce('transfer')", "announce('finalize')", "announce('confirmed')", 'result.error!==null', 'if(busyForms.has(f)||blocked)return;', 'submit.disabled=true', 'file.size<=0'):
  if marker not in core: errors.append(f'Téléversement administratif: {marker}')
 if 'data-document-upload-progress role="status"' not in html or 'aria-describedby="admin-document-upload-help"' not in html: errors.append('Étapes de téléversement non accessibles.')
 for marker in ('function documentActions(state)', "if(state==='review')return ['approved','archived']", 'documentActions(target.status).includes(nextStatus)', 'rows.map(renderAdminDocument)', 'documentAccessLabel(target.access_level)'):
  if marker not in core: errors.append(f'Cycle de vie documentaire: {marker}')
 if 'min-height:48px!important' not in css: errors.append('Cibles tactiles des boutons historiques non restaurées.')
 for marker in ('documentDeclaredSize(d.file_size_bytes)', 'Taille déclarée', 'Type déclaré', 'ne prouvent pas l’intégrité du fichier'):
  if marker not in core: errors.append(f'Métadonnées documentaires: {marker}')
 for marker in ('data-project-mode role="status"', 'data-new-project disabled'):
  if marker not in html: errors.append(f'Commandes du projet: {marker}')
 for marker in ('min-height:44px','overflow-wrap:anywhere','@media(max-width:480px)', 'font-size:max(1rem,16px)', 'min-height:48px', 'grid-template-columns:repeat(auto-fit,minmax(min(100%,9rem),1fr))'):
  if marker not in css: errors.append(f'CSS admin: {marker}')
 for marker in ('data-report-search','data-report-prev','data-report-next','data-report-page role="status"','data-admin-report-list="" aria-busy="true"'):
  if marker not in html: errors.append(f'Pagination des rapports: {marker}')
 if '/Admin/sinjira/' in html:
  errors.append('Ancien chemin /Admin/sinjira/ présent dans la console officielle.')
 if errors:
  print(f'ECHEC admin: {len(errors)} problème(s).')
  for e in errors: print('- '+e)
  return 1
 print(f'OK admin: route lowercase, {len(REQUIRED_TABS)} onglets/panneaux, diagnostic V24 et identifiants professionnels vérifiés.')
 return 0

if __name__=='__main__': raise SystemExit(main())
