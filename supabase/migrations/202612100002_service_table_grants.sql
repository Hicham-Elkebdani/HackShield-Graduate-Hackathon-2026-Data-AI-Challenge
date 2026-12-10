-- New hosted projects may have no default table privileges for service_role.
grant select, insert, update on table
    public.claims, public.evidence_stores, public.decisions
to service_role;
