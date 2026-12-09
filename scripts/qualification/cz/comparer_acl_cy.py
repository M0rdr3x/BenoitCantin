"""Compare two catalogue captures, offline. No database connection or approval."""
import argparse
import json
from pathlib import Path

TARGETS = {'PUBLIC', 'anon', 'authenticated'}
ROLES = {'anon', 'authenticated', 'service_role'}
SCHEMAS = {'public', 'private'}

def require(condition, message):
    if not condition:
        raise ValueError(message)

def indexed(items, fields, key):
    require(isinstance(items,list), 'liste requise')
    result = {}
    for item in items:
        require(isinstance(item,dict) and set(item)==set(fields), 'champs invalides')
        k=key(item)
        require(k not in result,'identité dupliquée')
        result[k]=item
    return result

def aclset(items):
    def key(a):
        require(all(isinstance(a[k],str) and a[k] for k in ('grantor','grantee','privilege')) and type(a['grantable']) is bool, 'ACL invalide')
        return tuple(a[k] for k in ('grantor','grantee','privilege','grantable'))
    return set(indexed(items,('grantor','grantee','privilege','grantable'),key))

def targeted(a):
    return a[1] in TARGETS and a[2]=='MAINTAIN'

def parse(d):
    require(isinstance(d,dict) and set(d)=={'server_version_num','tables','defaults'}, 'capture invalide')
    require(type(d['server_version_num']) is int and d['server_version_num']>=170000,'PG17 requis')
    def table_key(t):
        require(t['schema'] in SCHEMAS and isinstance(t['name'],str) and t['name'] and isinstance(t['owner'],str) and t['owner'] and t['kind'] in ('r','p') and type(t['rls']) is bool and type(t['force_rls']) is bool,'table invalide')
        return t['schema'],t['name']
    tables=indexed(d['tables'],('schema','name','owner','kind','rls','force_rls','acl','columns','effective_maintain'),table_key)
    require(bool(tables),'périmètre vide')
    for t in tables.values():
        t['acl']=aclset(t['acl'])
        cols=indexed(t['columns'],('name','num','acl'),lambda c:c['num'])
        for c in cols.values():
            require(type(c['num']) is int and c['num']>0 and isinstance(c['name'],str) and c['name'],'colonne invalide')
            c['acl']=aclset(c['acl'])
        t['columns']=cols
        require(isinstance(t['effective_maintain'],dict) and set(t['effective_maintain'])==ROLES and all(type(v) is bool for v in t['effective_maintain'].values()),'droits effectifs invalides')
    def default_key(a):
        require(a['schema'] in SCHEMAS|{''} and isinstance(a['owner'],str) and a['owner'],'ACL par défaut invalide')
        return a['schema'],a['owner']
    defaults=indexed(d['defaults'],('schema','owner','acl'),default_key)
    defaults={k:aclset(v['acl']) for k,v in defaults.items()}
    return tables,defaults

def compare(before,after):
    # Deep copy: parsing normalizes order and sets, without mutating caller data.
    b,bd=parse(json.loads(json.dumps(before)))
    a,ad=parse(json.loads(json.dumps(after)))
    errors=[]; removed_tables=removed_defaults=affected=0
    if before['server_version_num']!=after['server_version_num']: errors.append('version serveur modifiée')
    if set(b)!=set(a): errors.append('périmètre des tables modifié')
    for k in sorted(set(b)&set(a)):
        x,y=b[k],a[k]; label='.'.join(k)
        clients=x['effective_maintain']['anon'] or x['effective_maintain']['authenticated']
        targets={v for v in x['acl'] if targeted(v)}
        if clients: affected+=1
        if clients and (x['owner']!='postgres' or not targets): errors.append(label+': préconditions non satisfaites')
        if any(v[0]!='postgres' or v[3] for v in targets): errors.append(label+': délégation cible inattendue')
        expected=x['acl']-targets if clients and x['owner']=='postgres' else x['acl']
        removed_tables+=len(x['acl']-expected)
        if y['acl']!=expected: errors.append(label+': ACL de table divergente')
        if any(x[f]!=y[f] for f in ('owner','kind','rls','force_rls','columns')): errors.append(label+': propriétaire, RLS ou ACL de colonne modifiés')
        if y['effective_maintain']['anon'] or y['effective_maintain']['authenticated']: errors.append(label+': MAINTAIN client résiduel')
        if y['effective_maintain']['service_role']!=x['effective_maintain']['service_role']: errors.append(label+': MAINTAIN serveur modifié')
    for k in sorted(set(bd)|set(ad)):
        x,y=bd.get(k,set()),ad.get(k,set()); targets={v for v in x if targeted(v)}
        if k==('', 'postgres') and targets: errors.append('ACL globale cible non autorisée')
        if k[0] in SCHEMAS and k[1]=='postgres':
            if any(v[0]!='postgres' or v[3] for v in targets): errors.append('ACL par défaut: délégation inattendue')
            expected=x-targets; removed_defaults+=len(targets)
        else: expected=x
        if y!=expected: errors.append('ACL par défaut divergente: '+str(k))
    return {'catalogue_compliant':not errors,'errors':errors,'tables_compared':len(set(a)&set(b)),'affected_before':affected,'expected_table_acl_removals':removed_tables,'expected_default_acl_removals':removed_defaults,'production_authorized':False,'limitation':'Comparaison hors ligne de captures fournies, non authentifiées. Ne prouve ni fraîcheur, ni absence de changement hors périmètre, ni fonctionnement métier.'}

def load(p):
    def unique(pairs):
        d={}
        for k,v in pairs:
            require(k not in d,'clé JSON dupliquée');d[k]=v
        return d
    return json.loads(Path(p).read_text(encoding='utf-8'),object_pairs_hook=unique)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('before');p.add_argument('after');ns=p.parse_args()
    try: result=compare(load(ns.before),load(ns.after))
    except (ValueError,TypeError,KeyError,OSError) as e:
        print(json.dumps({'catalogue_compliant':False,'production_authorized':False,'error':str(e)},ensure_ascii=False));raise SystemExit(2)
    print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(0 if result['catalogue_compliant'] else 1)
