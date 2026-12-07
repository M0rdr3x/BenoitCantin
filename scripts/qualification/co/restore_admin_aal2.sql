-- CO : proposition de restauration pour reconstruction locale uniquement.
-- Source : historique Supabase 20260821012018, confirmé par pg_get_functiondef.
-- CREATE sans OR REPLACE : refuse d'écraser une fonction déjà présente.
create function private.require_sinjira_admin_aal2()
returns uuid
language plpgsql
stable
security definer
set search_path=pg_catalog,public,auth
as $$
declare
  v_user uuid:=auth.uid();
  v_role text:=coalesce(auth.jwt()->>'role','');
begin
  if v_role='service_role' then return v_user; end if;
  if v_user is null or not public.is_sinjira_admin(v_user) then raise exception 'ADMIN_REQUIRED'; end if;
  if coalesce(auth.jwt()->>'aal','aal1')<>'aal2' then raise exception 'MFA_REQUIRED'; end if;
  return v_user;
end;
$$;
revoke all on function private.require_sinjira_admin_aal2() from public,anon,authenticated;
grant execute on function private.require_sinjira_admin_aal2() to service_role;
