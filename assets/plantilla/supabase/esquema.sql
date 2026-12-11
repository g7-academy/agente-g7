-- CRM compartido del agente (opcional). Córrelo en Supabase › SQL Editor.
-- El agente escribe con la llave SECRETA desde el servidor; el panel del equipo lee con usuarios autenticados.

create table if not exists crm_leads (
  id           bigint generated always as identity primary key,
  canal        text not null,
  canal_id     text not null,
  nombre       text,
  telefono     text,
  correo       text,
  sucursal     text,
  estado       text not null default 'nuevo',
  escalado     boolean not null default false,
  baja         boolean not null default false,
  creado       timestamptz not null default now(),
  actualizado  timestamptz not null default now(),
  unique (canal, canal_id)
);

create table if not exists crm_citas (
  id              bigint generated always as identity primary key,
  agente_cita_id  bigint not null unique,
  canal           text not null,
  canal_id        text not null,
  sucursal        text not null,
  fecha           date not null,
  hora            text not null,
  estado          text not null default 'activa',
  creado          timestamptz not null default now()
);

create table if not exists crm_mensajes (
  id        bigint generated always as identity primary key,
  canal     text not null,
  canal_id  text not null,
  rol       text not null,
  texto     text not null,
  creado    timestamptz not null default now()
);

create index if not exists crm_mensajes_persona on crm_mensajes (canal, canal_id, creado);

-- Mantener "actualizado" al día
create or replace function crm_tocar() returns trigger language plpgsql as $$
begin new.actualizado = now(); return new; end $$;
drop trigger if exists crm_leads_tocar on crm_leads;
create trigger crm_leads_tocar before update on crm_leads for each row execute function crm_tocar();

-- RLS: nadie entra con la llave pública. El panel lee y actualiza solo con sesión iniciada.
alter table crm_leads    enable row level security;
alter table crm_citas    enable row level security;
alter table crm_mensajes enable row level security;

create policy "equipo lee leads"       on crm_leads    for select to authenticated using (true);
create policy "equipo marca estados"   on crm_leads    for update to authenticated using (true) with check (true);
create policy "equipo lee citas"       on crm_citas    for select to authenticated using (true);
create policy "equipo lee mensajes"    on crm_mensajes for select to authenticated using (true);
-- La llave secreta (servidor) se salta RLS: por eso nunca va en una página ni en GitHub.
