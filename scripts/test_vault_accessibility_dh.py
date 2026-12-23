#!/usr/bin/env python3
"""Local real Chromium DOM test; synthetic responses only, all network intercepted."""
import os
import re
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
HTML = Path(os.environ.get('VAULT_TEST_HTML', ROOT / 'compte/registre-personnel.html'))
JS = Path(os.environ.get('VAULT_TEST_SOURCE', ROOT / 'assets/js/sinjira-consciousness-vault-v25.js'))
STUB = '''
window.vaultPending=[];
const authSession=(user='synthetic',sid='synthetic-auth',aal='aal2')=>({user:{id:user},access_token:'header.'+btoa(JSON.stringify({sub:user,session_id:sid,aal}))+'.signature'});
export const getSupabase=()=>({auth:{onAuthStateChange(callback){window.vaultAuthChange=callback;callback('INITIAL_SESSION',authSession());}},functions:{invoke:(_name,{body})=>new Promise(resolve=>window.vaultPending.push({body,resolve}))}});
export const requireUser=async()=>({id:'synthetic'});
export const escapeHtml=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
export const formatDate=()=> 'Date synthétique';
export const setStatus=(node,msg,type)=>{node.textContent=msg;node.setAttribute('role',type==='error'?'alert':'status');node.setAttribute('aria-live',type==='error'?'assertive':'polite');};
'''

def load_page(page):
    # Offline document: real HTML and local styles, isolated vault module with synthetic imports.
    html = re.sub(r'<script\b[^>]*>.*?</script>', '', HTML.read_text(), flags=re.S|re.I)
    def inline_css(match):
        href = re.search(r'href="([^"]+)"', match.group(0))
        if not href or 'stylesheet' not in match.group(0):
            return ''
        path = href.group(1).split('?')[0].removeprefix('../').lstrip('/')
        css = (ROOT / path).resolve()
        assert css.is_relative_to(ROOT) and css.is_file()
        return '<style>' + css.read_text() + '</style>'
    html = re.sub(r'<link\b[^>]*>', inline_css, html, flags=re.I)
    page.route('**/*', lambda route: route.abort())
    page.set_content(html, wait_until='domcontentloaded')
    source = re.sub(r'^import [^\n]*;\n', '', JS.read_text(), count=1)
    page.add_script_tag(content=STUB.replace('export ', '') + '\n' + source)


def reply(page, action, data):
    page.wait_for_function('(action)=>window.vaultPending.some(p=>p.body.action===action)', arg=action)
    page.evaluate('''([action,data])=>{const i=window.vaultPending.findIndex(p=>p.body.action===action);window.vaultPending.splice(i,1)[0].resolve({data,error:null});}''', [action,data])


def run(browser, width, height, mobile):
    context=browser.new_context(viewport={'width':width,'height':height}, is_mobile=mobile, has_touch=mobile, service_workers='block', offline=True)
    page=context.new_page()
    load_page(page)
    status=page.locator('[data-vault-status]')
    opened=page.locator('[data-vault-open-heading]')
    locked=page.locator('[data-vault-locked-heading]')
    opener=page.locator('[data-vault-open]')
    lock=page.locator('[data-vault-lock]')
    workspace=page.locator('[data-vault-workspace]')
    expect(status).to_contain_text('Coffre verrouillé')
    expect(workspace).to_be_hidden()
    opener.focus(); page.keyboard.press('Enter')
    reply(page,'open_session',{'ok':True,'vault_session_id':'synthetic-session-1','expires_in_seconds':300})
    page.wait_for_function("()=>window.vaultPending.some(p=>p.body.action==='list_entries')")
    expect(status).to_be_visible(); expect(opened).to_be_focused(); expect(lock).to_be_enabled()
    lock.focus(); page.keyboard.press('Enter')
    expect(locked).to_be_focused(); expect(workspace).to_be_hidden()
    reply(page,'revoke_session',{'ok':True}); reply(page,'list_entries',{'ok':True,'entries':[{'id':'entry','entry_type':'note','content_payload':'SYNTHETIC_PRIVATE'}]})
    expect(opener).to_be_enabled(); expect(page.locator('[data-vault-entry-count]')).to_have_text('0')
    assert 'SYNTHETIC_PRIVATE' not in page.locator('[data-vault-entries]').inner_text()
    opener.focus(); page.keyboard.press('Enter'); reply(page,'open_session',{'ok':True,'vault_session_id':'synthetic-session-2','expires_in_seconds':300})
    reply(page,'list_entries',{'ok':True,'entries':[]}); expect(status).to_contain_text('Registre personnel ouvert')
    expect(status).to_be_visible(); expect(opened).to_be_focused()
    page.locator('[data-vault-entry-content]').fill('SYNTHETIC_DRAFT')
    page.locator('[data-vault-submit]').click()
    reply(page,'create_entry',{'ok':False,'code':'REQUEST_TOO_LARGE'})
    expect(status).to_contain_text('trop volumineuse'); expect(status).to_be_visible(); expect(status).to_have_attribute('role','alert')
    expect(workspace).to_be_visible()
    page.locator('[data-vault-entry-content]').focus()
    page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide'))")
    expect(workspace).to_be_hidden(); expect(page.locator('[data-vault-entry-content]')).to_have_value('')
    expect(page.locator('[data-vault-entry-count]')).to_have_text('0')
    # A same-session token refresh must not close the vault, but a downgrade must.
    opener.focus(); page.keyboard.press('Enter')
    reply(page,'open_session',{'ok':True,'vault_session_id':'synthetic-session-3','expires_in_seconds':300})
    reply(page,'list_entries',{'ok':True,'entries':[{'id':'entry','entry_type':'note','content_payload':'SYNTHETIC_PRIVATE'}]})
    expect(page.locator('[data-vault-entries]')).to_contain_text('SYNTHETIC_PRIVATE')
    page.evaluate("window.vaultAuthChange('TOKEN_REFRESHED',authSession())")
    expect(workspace).to_be_visible()
    page.locator('[data-vault-entry-content]').fill('SYNTHETIC_DRAFT')
    page.locator('[data-vault-entry-content]').focus()
    page.evaluate("window.vaultAuthChange('TOKEN_REFRESHED',authSession('synthetic','synthetic-auth','aal1'))")
    expect(workspace).to_be_hidden(); expect(locked).to_be_focused()
    expect(page.locator('[data-vault-entry-content]')).to_have_value('')
    expect(page.locator('[data-vault-entry-count]')).to_have_text('0')
    assert 'SYNTHETIC_PRIVATE' not in page.locator('[data-vault-entries]').inner_text()
    # A sign-out during a pending read must not reintroduce private content.
    page.evaluate("window.vaultAuthChange('SIGNED_IN',authSession())")
    opener.focus(); page.keyboard.press('Enter')
    reply(page,'open_session',{'ok':True,'vault_session_id':'synthetic-session-4','expires_in_seconds':300})
    page.wait_for_function("()=>window.vaultPending.some(p=>p.body.action==='list_entries')")
    page.evaluate("window.vaultAuthChange('SIGNED_OUT',null)")
    reply(page,'list_entries',{'ok':True,'entries':[{'id':'entry','entry_type':'note','content_payload':'SYNTHETIC_PRIVATE'}]})
    expect(opener).to_be_enabled(); expect(workspace).to_be_hidden()
    assert 'SYNTHETIC_PRIVATE' not in page.locator('[data-vault-entries]').inner_text()
    # Strict confirmation: a truthy string is not an affirmative API envelope.
    page.evaluate("window.vaultAuthChange('SIGNED_IN',authSession())")
    opener.focus(); page.keyboard.press('Enter')
    reply(page,'open_session',{'ok':'false','vault_session_id':'synthetic-invalid','expires_in_seconds':300})
    expect(opener).to_be_enabled(); expect(workspace).to_be_hidden()
    assert page.evaluate("window.vaultPending.length") == 0
    # A malformed list is not an empty vault.
    opener.focus(); page.keyboard.press('Enter')
    reply(page,'open_session',{'ok':True,'vault_session_id':'synthetic-list','expires_in_seconds':300})
    reply(page,'list_entries',{'ok':True,'entries':None})
    expect(workspace).to_be_hidden(); expect(status).to_contain_text('réponse du coffre est invalide')
    opener.focus(); page.keyboard.press('Enter')
    reply(page,'open_session',{'ok':True,'vault_session_id':'synthetic-mutations','expires_in_seconds':300})
    entry={'id':'12345678-1234-4234-8234-123456789abc','entry_type':'note','content_payload':'SYNTHETIC_PRIVATE'}
    reply(page,'list_entries',{'ok':True,'entries':[entry]})
    expect(status).to_contain_text('Registre personnel ouvert')
    content=page.locator('[data-vault-entry-content]')
    submit=page.locator('[data-vault-submit]')
    # Missing/invalid creation acknowledgement must preserve the draft.
    content.fill('SYNTHETIC_DRAFT')
    for response in [{'ok':True}, {'ok':True,'entry_id':'not-a-uuid'}]:
        submit.click(); reply(page,'create_entry',response)
        expect(status).to_contain_text('n’a pas confirmé'); expect(content).to_have_value('SYNTHETIC_DRAFT')
        expect(submit).to_be_enabled()
        assert page.evaluate("window.vaultPending.length") == 0
    # Positive creation acknowledgement still clears the draft and reloads.
    submit.click(); reply(page,'create_entry',{'ok':True,'entry_id':entry['id']})
    reply(page,'list_entries',{'ok':True,'entries':[entry]})
    expect(submit).to_be_enabled(); expect(content).to_have_value('')
    page.locator('[data-vault-edit]').click(); content.fill('SYNTHETIC_EDIT')
    for flag in [False,'true',None]:
        submit.click(); reply(page,'update_entry',{'ok':True,'updated':flag})
        expect(status).to_contain_text('n’a pas confirmé'); expect(content).to_have_value('SYNTHETIC_EDIT')
        expect(submit).to_be_enabled()
        assert page.evaluate("window.vaultPending.length") == 0
    submit.click(); reply(page,'update_entry',{'ok':True,'updated':True})
    reply(page,'list_entries',{'ok':True,'entries':[entry]})
    expect(submit).to_be_enabled(); expect(content).to_have_value('')
    page.on('dialog',lambda dialog: dialog.accept())
    for flag in [False,'true',None]:
        page.locator('[data-vault-delete]').click(); reply(page,'delete_entry',{'ok':True,'deleted':flag})
        expect(status).to_contain_text('n’a pas confirmé'); expect(page.locator('[data-vault-entry-count]')).to_have_text('1')
        expect(page.locator('[data-vault-delete]')).to_be_enabled()
    page.locator('[data-vault-delete]').click(); reply(page,'delete_entry',{'ok':True,'deleted':True})
    expect(page.locator('[data-vault-entry-count]')).to_have_text('0')
    expect(status).to_contain_text('Entrée supprimée définitivement')
    print(f'PASS {width}x{height}: DH protections and DM strict response/mutation acknowledgements')
    context.close()


def main():
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),headless=True)
        for width,height,mobile in [(360,800,True),(768,1024,True),(1440,900,False)]:
            run(browser,width,height,mobile)
        browser.close()


if __name__=='__main__':
    main()
