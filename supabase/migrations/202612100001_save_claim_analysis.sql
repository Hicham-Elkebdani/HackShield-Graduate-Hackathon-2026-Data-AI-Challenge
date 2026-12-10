-- Each HTTP RPC call runs in a single database transaction.
create or replace function public.save_claim_analysis(p_claim jsonb, p_policy jsonb, p_result jsonb)
returns void
language plpgsql
security invoker
set search_path = ''
as $$
declare
    id text := p_claim->>'claim_id';
    verdict jsonb := p_result->'decision';
    store jsonb := p_result->'evidence_store';
begin
    if id is null or id is distinct from (verdict->>'claim_id')
       or id is distinct from (store->>'claim_id')
       or (p_claim->>'policy_id') is distinct from (p_policy->>'policy_id') then
        raise exception 'Inconsistent claim or policy identifiers';
    end if;
    insert into public.claims (claim_id, policy_id, incident_date, incident_type, input_json)
    values (id, p_claim->>'policy_id', (p_claim#>>'{incident,date}')::date, p_claim#>>'{incident,type}',
            jsonb_build_object('claim', p_claim, 'policy', p_policy))
    on conflict (claim_id) do update set policy_id = excluded.policy_id, incident_date = excluded.incident_date,
        incident_type = excluded.incident_type, input_json = excluded.input_json;

    insert into public.evidence_stores (claim_id, evidence_json) values (id, store)
    on conflict (claim_id) do update set evidence_json = excluded.evidence_json;

    insert into public.decisions (claim_id, decision, route, fraud_score, result_json)
    values (id, verdict->>'decision', verdict->>'route', (verdict->>'fraud_score')::numeric, p_result)
    on conflict (claim_id) do update set decision = excluded.decision, route = excluded.route,
        fraud_score = excluded.fraud_score, result_json = excluded.result_json;
end;
$$;

revoke all on function public.save_claim_analysis(jsonb, jsonb, jsonb) from public, anon, authenticated;
grant execute on function public.save_claim_analysis(jsonb, jsonb, jsonb) to service_role;
