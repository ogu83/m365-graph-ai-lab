-- Tenant onboarding table (episode 1).
-- One row per customer tenant that has granted admin consent.
create table if not exists tenants (
    tenant_id     text primary key,          -- the tid claim, lower-case GUID
    display_name  text,
    consented_by  text,                      -- preferred_username of the admin who verified
    consented_at  text,                      -- UTC ISO-8601
    status        text not null default 'pending'
                  check (status in ('pending', 'active', 'suspended', 'removed'))
);
