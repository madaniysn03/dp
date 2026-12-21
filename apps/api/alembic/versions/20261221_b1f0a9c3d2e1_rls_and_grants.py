"""RLS PostgreSQL et droits du rôle applicatif minimal (décision D3).

Défense en profondeur : le backend filtre déjà chaque requête par boutique autorisée ;
la RLS garantit en plus qu'une requête exécutée avec le rôle applicatif ne voit et ne
modifie que les lignes de la boutique positionnée dans app.store_id, et seulement si
l'utilisateur app.user_id en est membre (ou, en lecture, si c'est la démo publique).

Le rôle propriétaire (migrations, scripts d'exploitation) n'est pas soumis à la RLS.

Revision ID: b1f0a9c3d2e1
Revises: 7c2268bfc84a
"""

from alembic import op

from app.core.config import get_settings

revision = "b1f0a9c3d2e1"
down_revision = "7c2268bfc84a"
branch_labels = None
depends_on = None

STORE_SCOPED = [
    "products", "carriers", "orders", "order_items", "order_costs", "order_status_events", "order_cod",
    "ad_spend", "ad_coverage", "settlements", "settlement_allocations", "import_batches", "import_errors",
    "manual_overrides", "audit_events",
]

FUNCTIONS = """
CREATE FUNCTION app_current_user_id() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;

CREATE FUNCTION app_current_store_id() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.store_id', true), '')::uuid $$;

-- SECURITY DEFINER : lit workspace_members sans récursion de politique.
CREATE FUNCTION app_user_workspace_ids() RETURNS SETOF uuid LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp AS
$$ SELECT workspace_id FROM workspace_members WHERE auth_user_id = app_current_user_id() $$;

CREATE FUNCTION app_user_writable_workspace_ids() RETURNS SETOF uuid LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp AS
$$ SELECT workspace_id FROM workspace_members
    WHERE auth_user_id = app_current_user_id() AND role IN ('OWNER', 'MEMBER') $$;

CREATE FUNCTION app_workspace_has_members(ws uuid) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp AS
$$ SELECT EXISTS (SELECT 1 FROM workspace_members WHERE workspace_id = ws) $$;

CREATE FUNCTION app_store_readable() RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp AS
$$ SELECT EXISTS (
      SELECT 1 FROM stores s
       WHERE s.id = app_current_store_id()
         AND (s.is_public_demo OR s.workspace_id IN (SELECT app_user_workspace_ids()))) $$;

CREATE FUNCTION app_store_writable() RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = public, pg_temp AS
$$ SELECT EXISTS (
      SELECT 1 FROM stores s
       WHERE s.id = app_current_store_id()
         AND NOT s.is_public_demo
         AND s.workspace_id IN (SELECT app_user_writable_workspace_ids())) $$;
"""


def upgrade() -> None:
    role = get_settings().db_app_role
    op.execute(FUNCTIONS)
    op.execute("REVOKE ALL ON FUNCTION app_current_user_id(), app_current_store_id(), app_user_workspace_ids(),"
               " app_user_writable_workspace_ids(), app_workspace_has_members(uuid), app_store_readable(),"
               " app_store_writable() FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION app_current_user_id(), app_current_store_id(), app_user_workspace_ids(),"
               f" app_user_writable_workspace_ids(), app_workspace_has_members(uuid), app_store_readable(),"
               f" app_store_writable() TO {role}")

    # Droits DML uniquement (pas de DDL, pas de TRUNCATE).
    tables = ["workspaces", "workspace_members", "stores", *STORE_SCOPED]
    for t in tables:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {t} TO {role}")
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
    op.execute(f"GRANT INSERT ON leads TO {role}")  # leads : écriture seule, lecture par l'exploitant
    op.execute("ALTER TABLE leads ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY leads_insert ON leads FOR INSERT TO {role} WITH CHECK (true)")

    # Espaces de travail
    op.execute(f"CREATE POLICY ws_select ON workspaces FOR SELECT TO {role} USING (id IN (SELECT app_user_workspace_ids()))")
    op.execute(f"CREATE POLICY ws_insert ON workspaces FOR INSERT TO {role} WITH CHECK (app_current_user_id() IS NOT NULL)")
    op.execute(f"CREATE POLICY ws_update ON workspaces FOR UPDATE TO {role}"
               " USING (id IN (SELECT app_user_writable_workspace_ids()))")
    op.execute(f"CREATE POLICY ws_delete ON workspaces FOR DELETE TO {role}"
               " USING (id IN (SELECT workspace_id FROM workspace_members"
               "   WHERE auth_user_id = app_current_user_id() AND role = 'OWNER'))")

    # Membres : chacun ne voit que ses appartenances ; on ne peut se rattacher qu'à un espace sans membre
    # (création d'espace). Les invitations (P1) passeront par un flux serveur dédié.
    op.execute(f"CREATE POLICY wm_select ON workspace_members FOR SELECT TO {role}"
               " USING (auth_user_id = app_current_user_id())")
    op.execute(f"CREATE POLICY wm_insert ON workspace_members FOR INSERT TO {role}"
               " WITH CHECK (auth_user_id = app_current_user_id() AND role = 'OWNER'"
               "             AND NOT app_workspace_has_members(workspace_id))")
    op.execute(f"CREATE POLICY wm_delete ON workspace_members FOR DELETE TO {role}"
               " USING (auth_user_id = app_current_user_id())")

    # Boutiques
    op.execute(f"CREATE POLICY stores_select ON stores FOR SELECT TO {role}"
               " USING (is_public_demo OR workspace_id IN (SELECT app_user_workspace_ids()))")
    op.execute(f"CREATE POLICY stores_insert ON stores FOR INSERT TO {role}"
               " WITH CHECK (NOT is_public_demo AND workspace_id IN (SELECT app_user_writable_workspace_ids()))")
    op.execute(f"CREATE POLICY stores_update ON stores FOR UPDATE TO {role}"
               " USING (NOT is_public_demo AND workspace_id IN (SELECT app_user_writable_workspace_ids()))"
               " WITH CHECK (NOT is_public_demo AND workspace_id IN (SELECT app_user_writable_workspace_ids()))")
    op.execute(f"CREATE POLICY stores_delete ON stores FOR DELETE TO {role}"
               " USING (NOT is_public_demo AND workspace_id IN (SELECT workspace_id FROM workspace_members"
               "   WHERE auth_user_id = app_current_user_id() AND role = 'OWNER'))")

    # Tables métier : boutique courante uniquement
    for t in STORE_SCOPED:
        op.execute(f"CREATE POLICY {t}_read ON {t} FOR SELECT TO {role}"
                   " USING (store_id = app_current_store_id() AND (SELECT app_store_readable()))")
        for action, clause in (("ins", "INSERT"), ("upd", "UPDATE"), ("del", "DELETE")):
            using = "" if clause == "INSERT" else                 " USING (store_id = app_current_store_id() AND (SELECT app_store_writable()))"
            check = "" if clause == "DELETE" else                 " WITH CHECK (store_id = app_current_store_id() AND (SELECT app_store_writable()))"
            op.execute(f"CREATE POLICY {t}_{action} ON {t} FOR {clause} TO {role}{using}{check}")


def downgrade() -> None:
    role = get_settings().db_app_role
    for t in ["workspaces", "workspace_members", "stores", "leads", *STORE_SCOPED]:
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS {t}_read ON {t}")
        for a in ("ins", "upd", "del"):
            op.execute(f"DROP POLICY IF EXISTS {t}_{a} ON {t}")
        op.execute(f"REVOKE ALL ON {t} FROM {role}")
    for p, t in [("leads_insert", "leads"), ("ws_select", "workspaces"), ("ws_insert", "workspaces"),
                 ("ws_update", "workspaces"), ("ws_delete", "workspaces"), ("wm_select", "workspace_members"),
                 ("wm_insert", "workspace_members"), ("wm_delete", "workspace_members"),
                 ("stores_select", "stores"), ("stores_insert", "stores"), ("stores_update", "stores"),
                 ("stores_delete", "stores")]:
        op.execute(f"DROP POLICY IF EXISTS {p} ON {t}")
    op.execute("DROP FUNCTION IF EXISTS app_store_writable(), app_store_readable(), app_workspace_has_members(uuid),"
               " app_user_writable_workspace_ids(), app_user_workspace_ids(), app_current_store_id(),"
               " app_current_user_id()")
