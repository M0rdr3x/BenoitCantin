#!/usr/bin/env python3
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
MIG=ROOT/'supabase/migrations/20260820001600_sinjira_v24_4_79_community_safety_center.sql'
TEST=ROOT/'supabase/tests/community_safety_v24_4_79.test.sql'
COMMON=ROOT/'assets/js/sinjira-social-common.js'
SAFETY=ROOT/'assets/js/sinjira-social-safety-v24-4-79.js'
CENTER=ROOT/'assets/js/sinjira-social-safety-center-v24-4-79.js'
REAL=ROOT/'assets/js/sinjira-community-real.js'
CHAR=ROOT/'assets/js/sinjira-community-character.js'
SECURITY=ROOT/'compte/securite.html'
COMMUNITY=ROOT/'compte/communaute.html'
CHAR_PAGE=ROOT/'compte/reseau-personnage.html'
CSS=ROOT/'assets/css/sinjira-social-safety-v24-4-79.css'
ADMIN_EDGE=ROOT/'supabase/functions/admin-social-v20/index.ts'
LEDGER=ROOT/'supabase/production-migration-ledger.txt'


def require(text,markers,label):
    missing=[m for m in markers if m.lower() not in text.lower()]
    if missing: raise AssertionError(f'{label}: marqueurs absents: {missing}')


def forbid(text,markers,label):
    found=[m for m in markers if m.lower() in text.lower()]
    if found: raise AssertionError(f'{label}: marqueurs interdits: {found}')


def ui_version_at_least(text, marker, minimum, label):
    match=re.search(rf"{re.escape(marker)}=['\"]24\.4\.(\d+)['\"]",text,re.I)
    if not match or int(match.group(1))<minimum:
        raise AssertionError(f'{label}: version UI/runtime antérieure à V24.4.{minimum} ou absente')


def html_runtime_at_least(text, minimum, label):
    match=re.search(r'data-social-runtime=["\']24\.4\.(\d+)["\']',text,re.I)
    if not match or int(match.group(1))<minimum:
        raise AssertionError(f'{label}: data-social-runtime antérieur à V24.4.{minimum} ou absent')


def main():
    mig=MIG.read_text('utf-8',errors='ignore')
    test=TEST.read_text('utf-8',errors='ignore')
    common=COMMON.read_text('utf-8',errors='ignore')
    safety=SAFETY.read_text('utf-8',errors='ignore')
    center=CENTER.read_text('utf-8',errors='ignore')
    real=REAL.read_text('utf-8',errors='ignore')
    char=CHAR.read_text('utf-8',errors='ignore')
    security=SECURITY.read_text('utf-8',errors='ignore')
    community=COMMUNITY.read_text('utf-8',errors='ignore')
    char_page=CHAR_PAGE.read_text('utf-8',errors='ignore')
    css=CSS.read_text('utf-8',errors='ignore')
    admin=ADMIN_EDGE.read_text('utf-8',errors='ignore')
    ledger=LEDGER.read_text('utf-8',errors='ignore')

    require(mig,[
        'public.social_report_content','public.social_my_blocks','public.social_unblock_user','public.social_my_reports',
        "'snapshot_source','server'","'identity_data_included',false",'social_real_posts','social_real_comments',
        'social_character_posts','social_character_comments','social_real_messages','social_character_messages',
        'SOCIAL_REPORT_SELF_FORBIDDEN','SOCIAL_REPORT_ALREADY_OPEN','SOCIAL_REPORT_RATE_LIMIT',"interval '1 hour'",
        'public.sinjira_can_social_interact','public.social_is_blocked','insert into public.social_blocks',
        'where b.blocker_user_id=auth.uid()','where r.reporter_user_id=auth.uid()',
        'revoke all on function public.social_report_content','grant execute on function public.social_report_content'
    ],'migration V24.4.79')
    forbid(mig,['openai','anthropic','stripe','twilio','pg_net','http_post','snapshot jsonb'],'migration V24.4.79')

    require(common,["rpc('social_report_content'"],'helper social commun')
    runtime=re.search(r"SOCIAL_RUNTIME_VERSION='24\.4\.(\d+)'",common)
    if not runtime or int(runtime.group(1))<79:
        raise AssertionError('helper social commun: runtime antérieur à V24.4.79 ou absent')
    forbid(common,[".from('social_reports').insert",'.from("social_reports").insert'],'helper social commun')
    require(safety,['Sécurité communautaire','snapshot utilisé comme preuve',"rpc('social_report_content'",'p_block:block','active.busy','data?.ok!==true','data.blocked!==block','navigator.onLine===false','data-social-report-feedback','if(!current.canProceed())','type="radio" name="reason"','<fieldset class="social-report-reasons"','<span>Bloquer aussi ce membre'],'dialogue signalement')
    require(real,['data-report-comment','openSocialReport'],'Communauté réelle')
    ui_version_at_least(real,'UI_VERSION',79,'Communauté réelle')
    require(char,['data-report-comment','openSocialReport'],'Réseau personnage')
    for client in (real,char):
        require(client,['async function submitText','navigator.onLine===false','error!==null',
                        'PUBLICATION_UNCONFIRMED','refreshRequired=true','if(generation!==loadGeneration)return',
                        'drafts.get(card.dataset.post)','next.setSelectionRange(...selection)',
                        'target.isConnected===false','data-comment-form method="post"',
                        'async function toggleReaction','liked!==(displayed===','mutation?.error!==null',
                        'REACTIONS_READ_UNCONFIRMED','if(attempted)refreshRequired=true'],'protection UX des publications')
    ui_version_at_least(char,'UI_VERSION',79,'Réseau personnage')
    require(center,["rpc('social_my_blocks'","rpc('social_unblock_user'","rpc('social_my_reports'",'Débloquer','result.data!==true','async function refresh()','confirmUnblock','navigator.onLine===false','Promise.allSettled','validList'],'centre sécurité client')
    require(security,['Blocages et signalements','data-social-blocks','data-social-reports','sinjira-social-safety-center-v24-4-79.js'],'page Sécurité')
    require(community,['sinjira-social-safety-v24-4-79.css','Gérer mes blocages et signalements'],'page Communauté')
    html_runtime_at_least(community,79,'page Communauté')
    require(char_page,['sinjira-social-safety-v24-4-79.css','Mes blocages et signalements'],'page Réseau personnage')
    html_runtime_at_least(char_page,79,'page Réseau personnage')
    require(css,['.social-report-dialog','.social-safety-grid','.social-report-status','.social-report-reasons','minmax(0,1.25rem) minmax(0,1fr)'],'styles V24.4.79')
    legacy=(ROOT/'assets/js/sinjira-social-blocks.js').read_text('utf-8')
    legacy_page=(ROOT/'compte/blocages.html').read_text('utf-8')
    require(legacy,['await requireCommunityUser()', "await import('./sinjira-social-safety-center-v24-4-79.js?v=24.4.101')"],'adaptateur blocages')
    forbid(legacy,[".from('social_blocks')",".from('social_profiles')"],'adaptateur blocages')
    require(legacy_page,['data-social-blocks','data-social-safety-refresh','data-social-safety-status','securite.html#community-safety-title'],'page historique blocages')
    require(test,['select plan(20)','snapshot_source','social_my_blocks','social_my_reports'],'pgTAP V24.4.79')
    require(admin,['canonicalUser','reportTargetUser'],'admin social canonique')
    forbid(admin,['if(snap.user_id)','if(snap.sender_user_id)','return snap.user_id','return snap.sender_user_id'],'admin social canonique')

    require(ledger,['20260820001600 sinjira_v24_4_79_community_safety_center'],'ledger production V24.4.79')
    if (ROOT/'supabase/migrations/20260820000500_sinjira_v24_4_79_community_safety_center.sql').exists():
        raise AssertionError('ancien timestamp local V24.4.79 encore présent')

    print('OK V24.4.79+: migration canonique production, signalements communautaires canoniques, commentaires signalables, blocage unifié et interfaces plus récentes compatibles.')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
