"""Split the mixed work tree into Endeavour containers and typed items."""

from alembic import op

revision = "0006"
down_revision = "0005"

ZERO_UUID = "00000000-0000-0000-0000-000000000000"


def upgrade() -> None:
    for sql in [
        # Preserve the 1.4 rows while freeing the public names for the new shape.
        "ALTER TABLE endeavour_links RENAME TO endeavour_links_legacy",
        "ALTER TABLE commitment_checkins RENAME TO commitment_checkins_legacy",
        "ALTER TABLE endeavours RENAME TO endeavours_legacy",
        (
            "ALTER INDEX IF EXISTS endeavour_links_user_idx "
            "RENAME TO endeavour_links_legacy_user_idx"
        ),
        (
            "ALTER INDEX IF EXISTS commitment_checkins_user_date_idx "
            "RENAME TO commitment_checkins_legacy_user_date_idx"
        ),
        (
            "ALTER INDEX IF EXISTS endeavours_active_sibling_name_idx "
            "RENAME TO endeavours_legacy_sibling_name_idx"
        ),
        (
            "ALTER INDEX IF EXISTS endeavours_parent_sort_idx "
            "RENAME TO endeavours_legacy_parent_sort_idx"
        ),
        (
            "ALTER INDEX IF EXISTS endeavours_user_sort_idx "
            "RENAME TO endeavours_legacy_user_sort_idx"
        ),
        (
            "ALTER TABLE endeavours_legacy RENAME CONSTRAINT areas_pkey "
            "TO endeavours_legacy_pkey"
        ),
        (
            "ALTER TABLE endeavour_links_legacy RENAME CONSTRAINT endeavour_links_pkey "
            "TO endeavour_links_legacy_pkey"
        ),
        (
            "ALTER TABLE endeavour_links_legacy RENAME CONSTRAINT "
            "endeavour_links_pair_key TO endeavour_links_legacy_pair_key"
        ),
        (
            "ALTER TABLE commitment_checkins_legacy RENAME CONSTRAINT "
            "commitment_checkins_pkey TO commitment_checkins_legacy_pkey"
        ),
        (
            "ALTER TABLE commitment_checkins_legacy RENAME CONSTRAINT "
            "commitment_checkins_day_key TO commitment_checkins_legacy_day_key"
        ),
        # Containers are flat life areas.
        """CREATE TABLE endeavours (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            name varchar(80) NOT NULL,
            why text NOT NULL DEFAULT '',
            description text NOT NULL DEFAULT '',
            colour varchar(7) NOT NULL DEFAULT '#5ab9fc',
            icon varchar(64) NOT NULL DEFAULT 'Layers',
            review_cadence varchar(16) NOT NULL DEFAULT 'none',
            next_review_on date,
            status varchar(16) NOT NULL DEFAULT 'active',
            sort_order integer NOT NULL DEFAULT 0,
            archived_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            is_general boolean NOT NULL DEFAULT false,
            CONSTRAINT endeavours_colour_hex
                CHECK (colour ~ '^#[0-9a-fA-F]{6}$'),
            CONSTRAINT endeavours_status_check
                CHECK (status IN ('active','paused')),
            CONSTRAINT endeavours_review_check
                CHECK (review_cadence IN ('none','weekly','monthly','quarterly')))""",
        # Items belong to one container and optionally one parent item.
        """CREATE TABLE endeavour_items (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            endeavour_id uuid NOT NULL
                REFERENCES endeavours(id) ON DELETE CASCADE,
            parent_item_id uuid
                REFERENCES endeavour_items(id) ON DELETE SET NULL,
            kind varchar(16) NOT NULL,
            name varchar(80) NOT NULL,
            description text NOT NULL DEFAULT '',
            status varchar(16) NOT NULL DEFAULT 'active',
            priority smallint NOT NULL DEFAULT 0,
            due_at timestamptz,
            target_at timestamptz,
            times_per_week smallint,
            completed_at timestamptz,
            sort_order integer NOT NULL DEFAULT 0,
            archived_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT endeavour_items_kind_check CHECK (
                kind IN ('goal','project','milestone','task','commitment')),
            CONSTRAINT endeavour_items_status_check
                CHECK (status IN ('active','paused','done')),
            CONSTRAINT endeavour_items_priority_check
                CHECK (priority BETWEEN 0 AND 3),
            CONSTRAINT endeavour_items_weekly_check
                CHECK (times_per_week IS NULL OR times_per_week BETWEEN 1 AND 7),
            CONSTRAINT endeavour_items_parent_check
                CHECK (parent_item_id IS NULL OR parent_item_id <> id),
            CONSTRAINT endeavour_items_commitment_check CHECK (
                kind <> 'commitment'
                OR (times_per_week IS NOT NULL AND status <> 'done')))""",
        """CREATE TABLE endeavour_links (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            from_id uuid NOT NULL
                REFERENCES endeavour_items(id) ON DELETE CASCADE,
            to_id uuid NOT NULL
                REFERENCES endeavour_items(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT endeavour_links_order_check CHECK (from_id < to_id),
            CONSTRAINT endeavour_links_pair_key UNIQUE (from_id, to_id))""",
        """CREATE TABLE commitment_checkins (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            endeavour_id uuid NOT NULL
                REFERENCES endeavour_items(id) ON DELETE CASCADE,
            completed_on date NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT commitment_checkins_day_key
                UNIQUE (endeavour_id, completed_on))""",
        # Existing kind='endeavour' rows are now containers.
        """INSERT INTO endeavours (
            id, user_id, name, why, description, colour, icon, review_cadence,
            status, sort_order, archived_at, created_at, updated_at, is_general)
        SELECT id, user_id, name, '', description, colour, 'Layers', 'none',
            CASE WHEN status = 'paused' THEN 'paused' ELSE 'active' END,
            sort_order, archived_at, created_at, updated_at, false
        FROM endeavours_legacy
        WHERE kind = 'endeavour'""",
        # Keep a pre-existing container named General as the real General.
        """WITH ranked AS (
            SELECT id,
                row_number() OVER (
                    PARTITION BY user_id
                    ORDER BY (archived_at IS NOT NULL), created_at, id
                ) AS rn
            FROM endeavours
            WHERE lower(name) = 'general'
        )
        UPDATE endeavours e SET is_general = true
        FROM ranked r WHERE e.id = r.id AND r.rn = 1""",
        (
            "UPDATE endeavours SET archived_at = NULL, status = 'active' "
            "WHERE is_general"
        ),
        # Seed General for every configured owner.
        """INSERT INTO endeavours (
            user_id, name, why, description, colour, icon, review_cadence,
            status, sort_order, is_general, created_at, updated_at)
        SELECT o.id, 'General', '', '', '#5ab9fc', 'Layers', 'none',
            'active',
            COALESCE((SELECT max(e.sort_order) + 1 FROM endeavours e
                WHERE e.user_id = o.id), 0),
            true, now(), now()
        FROM owner_account o
        WHERE NOT EXISTS (SELECT 1 FROM endeavours e
            WHERE e.user_id = o.id AND e.is_general)""",
        # Walk the legacy parent chain once so every item can be placed.
        """CREATE TEMP TABLE legacy_walk AS
        WITH RECURSIVE walk AS (
            SELECT l.id AS item_id, l.parent_id AS ancestor_id, 1 AS depth
            FROM endeavours_legacy l
            WHERE l.kind <> 'endeavour'
            UNION ALL
            SELECT w.item_id, p.parent_id, w.depth + 1
            FROM walk w
            JOIN endeavours_legacy p ON p.id = w.ancestor_id
            WHERE w.depth < 100
        )
        SELECT w.item_id, w.ancestor_id, w.depth, a.kind AS ancestor_kind,
            a.user_id AS ancestor_user_id
        FROM walk w JOIN endeavours_legacy a ON a.id = w.ancestor_id""",
        # Nearest container ancestor, otherwise General.
        """CREATE TEMP TABLE legacy_container_map AS
        SELECT l.id AS item_id, l.user_id,
            COALESCE(
                (SELECT w.ancestor_id FROM legacy_walk w
                 WHERE w.item_id = l.id AND w.ancestor_kind = 'endeavour'
                 ORDER BY w.depth LIMIT 1),
                (SELECT g.id FROM endeavours g
                 WHERE g.user_id = l.user_id AND g.is_general)
            ) AS endeavour_id
        FROM endeavours_legacy l
        WHERE l.kind <> 'endeavour'""",
        # Copy every non-container row as an item; parent links come next.
        """INSERT INTO endeavour_items (
            id, user_id, endeavour_id, parent_item_id, kind, name, description,
            status, priority, due_at, target_at, times_per_week, completed_at,
            sort_order, archived_at, created_at, updated_at)
        SELECT l.id, l.user_id, m.endeavour_id, NULL, l.kind, l.name,
            l.description,
            CASE
                WHEN l.kind = 'commitment' THEN
                    CASE WHEN l.status = 'paused' THEN 'paused' ELSE 'active' END
                WHEN l.status IN ('active','paused','done') THEN l.status
                ELSE 'active'
            END,
            l.priority, l.due_at, l.target_at,
            CASE WHEN l.kind = 'commitment'
                THEN COALESCE(l.times_per_week, 1) ELSE l.times_per_week END,
            CASE WHEN l.kind = 'commitment' THEN NULL ELSE l.completed_at END,
            l.sort_order, l.archived_at, l.created_at, l.updated_at
        FROM endeavours_legacy l
        JOIN legacy_container_map m ON m.item_id = l.id
        WHERE l.kind <> 'endeavour'""",
        # Milestones need a goal or project. Find the ones with no valid parent.
        """CREATE TEMP TABLE orphan_milestones AS
        SELECT l.id AS item_id, l.user_id, m.endeavour_id
        FROM endeavours_legacy l
        JOIN legacy_container_map m ON m.item_id = l.id
        WHERE l.kind = 'milestone'
        AND NOT EXISTS (
            SELECT 1 FROM legacy_walk w
            JOIN legacy_container_map pm ON pm.item_id = w.ancestor_id
            WHERE w.item_id = l.id
            AND w.ancestor_kind IN ('goal','project')
            AND pm.endeavour_id = m.endeavour_id)""",
        """CREATE TEMP TABLE synthetic_projects AS
        SELECT gen_random_uuid() AS id, o.user_id, o.endeavour_id
        FROM (SELECT DISTINCT user_id, endeavour_id FROM orphan_milestones) o""",
        # A synthetic project keeps otherwise orphaned milestones inside their
        # container. The name is suffixed only if a legacy sibling already has it.
        """INSERT INTO endeavour_items (
            id, user_id, endeavour_id, parent_item_id, kind, name, description,
            status, priority, sort_order, created_at, updated_at)
        SELECT s.id, s.user_id, s.endeavour_id, NULL, 'project',
            'Migrated milestones' || CASE WHEN EXISTS (
                SELECT 1 FROM endeavour_items e
                WHERE e.user_id = s.user_id
                AND e.endeavour_id = s.endeavour_id
                AND e.parent_item_id IS NULL
                AND lower(e.name) LIKE 'migrated milestones%'
            ) THEN ' (' || substr(s.id::text, 1, 8) || ')' ELSE '' END,
            '', 'active', 0,
            COALESCE((SELECT max(e.sort_order) + 1 FROM endeavour_items e
                WHERE e.user_id = s.user_id AND e.endeavour_id = s.endeavour_id
                AND e.parent_item_id IS NULL), 0),
            now(), now()
        FROM synthetic_projects s""",
        """UPDATE endeavour_items e SET parent_item_id = s.id
        FROM orphan_milestones o
        JOIN synthetic_projects s
            ON s.user_id = o.user_id AND s.endeavour_id = o.endeavour_id
        WHERE e.id = o.item_id""",
        # A milestone keeps the nearest goal or project ancestor in its container.
        """UPDATE endeavour_items e SET parent_item_id = p.parent_id
        FROM (
            SELECT DISTINCT ON (w.item_id) w.item_id,
                w.ancestor_id AS parent_id
            FROM legacy_walk w
            JOIN endeavours_legacy l
                ON l.id = w.item_id AND l.kind = 'milestone'
            JOIN legacy_container_map im ON im.item_id = w.item_id
            JOIN legacy_container_map pm ON pm.item_id = w.ancestor_id
                AND pm.endeavour_id = im.endeavour_id
            WHERE w.ancestor_kind IN ('goal','project')
            ORDER BY w.item_id, w.depth
        ) p
        WHERE e.id = p.item_id""",
        # Tasks and commitments keep the nearest valid item ancestor, or stand
        # alone when there is none.
        """UPDATE endeavour_items e SET parent_item_id = p.parent_id
        FROM (
            SELECT DISTINCT ON (w.item_id) w.item_id,
                w.ancestor_id AS parent_id
            FROM legacy_walk w
            JOIN endeavours_legacy l
                ON l.id = w.item_id AND l.kind IN ('task','commitment')
            JOIN legacy_container_map im ON im.item_id = w.item_id
            JOIN legacy_container_map pm ON pm.item_id = w.ancestor_id
                AND pm.endeavour_id = im.endeavour_id
            WHERE w.ancestor_kind IN ('goal','project','milestone')
            ORDER BY w.item_id, w.depth
        ) p
        WHERE e.id = p.item_id""",
        # Reparenting can create duplicate active sibling names. Never delete a
        # row; give the later duplicate a stable suffix instead.
        """UPDATE endeavours e
        SET name = left(e.name, 40) || ' (' || e.id::text || ')'
        WHERE e.archived_at IS NULL AND e.id IN (
            SELECT id FROM (
                SELECT id,
                    row_number() OVER (
                        PARTITION BY user_id, lower(name)
                        ORDER BY is_general DESC, created_at, id
                    ) AS rn
                FROM endeavours WHERE archived_at IS NULL
            ) x WHERE rn > 1)""",
        """UPDATE endeavour_items e
        SET name = left(e.name, 40) || ' (' || e.id::text || ')'
        WHERE e.archived_at IS NULL AND e.id IN (
            SELECT id FROM (
                SELECT id,
                    row_number() OVER (
                        PARTITION BY user_id, endeavour_id, parent_item_id,
                            lower(name)
                        ORDER BY created_at, id
                    ) AS rn
                FROM endeavour_items WHERE archived_at IS NULL
            ) x WHERE rn > 1)""",
        # Links and check-ins survive only where both ends are items.
        """INSERT INTO endeavour_links (id, user_id, from_id, to_id, created_at)
        SELECT l.id, l.user_id, l.from_id, l.to_id, l.created_at
        FROM endeavour_links_legacy l
        WHERE l.from_id <> l.to_id
        AND EXISTS (SELECT 1 FROM endeavour_items i WHERE i.id = l.from_id)
        AND EXISTS (SELECT 1 FROM endeavour_items i WHERE i.id = l.to_id)""",
        """INSERT INTO commitment_checkins (
            id, user_id, endeavour_id, completed_on, created_at)
        SELECT c.id, c.user_id, c.endeavour_id, c.completed_on, c.created_at
        FROM commitment_checkins_legacy c
        JOIN endeavour_items i
            ON i.id = c.endeavour_id AND i.kind = 'commitment'""",
        # Container and sibling indexes.
        """CREATE UNIQUE INDEX endeavours_active_name_idx
        ON endeavours (user_id, lower(name)) WHERE archived_at IS NULL""",
        """CREATE UNIQUE INDEX endeavours_general_idx
        ON endeavours (user_id) WHERE is_general""",
        """CREATE INDEX endeavours_user_sort_idx
        ON endeavours (user_id, sort_order, lower(name))""",
        """CREATE UNIQUE INDEX endeavour_items_root_name_idx
        ON endeavour_items (user_id, endeavour_id, lower(name))
        WHERE archived_at IS NULL AND parent_item_id IS NULL""",
        """CREATE UNIQUE INDEX endeavour_items_sibling_name_idx
        ON endeavour_items (user_id, endeavour_id, parent_item_id, lower(name))
        WHERE archived_at IS NULL AND parent_item_id IS NOT NULL""",
        """CREATE INDEX endeavour_items_parent_sort_idx
        ON endeavour_items (
            user_id, endeavour_id, parent_item_id, sort_order, lower(name))""",
        ("CREATE INDEX endeavour_links_user_idx ON endeavour_links (user_id, from_id)"),
        (
            "CREATE INDEX commitment_checkins_user_date_idx "
            "ON commitment_checkins (user_id, completed_on)"
        ),
        (
            "GRANT SELECT, INSERT, UPDATE, DELETE ON "
            "endeavours, endeavour_items, endeavour_links, commitment_checkins "
            "TO hq_app"
        ),
        "DROP TABLE commitment_checkins_legacy",
        "DROP TABLE endeavour_links_legacy",
        "DROP TABLE endeavours_legacy",
        "DROP TABLE orphan_milestones",
        "DROP TABLE synthetic_projects",
        "DROP TABLE legacy_container_map",
        "DROP TABLE legacy_walk",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for sql in [
        "ALTER TABLE endeavour_links RENAME TO endeavour_links_v6",
        "ALTER TABLE commitment_checkins RENAME TO commitment_checkins_v6",
        "ALTER TABLE endeavour_items RENAME TO endeavour_items_v6",
        "ALTER TABLE endeavours RENAME TO endeavours_v6",
        (
            "ALTER TABLE endeavours_v6 RENAME CONSTRAINT endeavours_pkey "
            "TO endeavours_v6_pkey"
        ),
        (
            "ALTER TABLE endeavour_items_v6 RENAME CONSTRAINT endeavour_items_pkey "
            "TO endeavour_items_v6_pkey"
        ),
        (
            "ALTER TABLE endeavour_links_v6 RENAME CONSTRAINT endeavour_links_pkey "
            "TO endeavour_links_v6_pkey"
        ),
        (
            "ALTER TABLE endeavour_links_v6 RENAME CONSTRAINT "
            "endeavour_links_pair_key TO endeavour_links_v6_pair_key"
        ),
        (
            "ALTER TABLE commitment_checkins_v6 RENAME CONSTRAINT "
            "commitment_checkins_pkey TO commitment_checkins_v6_pkey"
        ),
        (
            "ALTER TABLE commitment_checkins_v6 RENAME CONSTRAINT "
            "commitment_checkins_day_key TO commitment_checkins_v6_day_key"
        ),
        "DROP INDEX IF EXISTS endeavour_links_user_idx",
        "DROP INDEX IF EXISTS commitment_checkins_user_date_idx",
        "DROP INDEX IF EXISTS endeavour_items_root_name_idx",
        "DROP INDEX IF EXISTS endeavour_items_sibling_name_idx",
        "DROP INDEX IF EXISTS endeavour_items_parent_sort_idx",
        "DROP INDEX IF EXISTS endeavours_active_name_idx",
        "DROP INDEX IF EXISTS endeavours_general_idx",
        "DROP INDEX IF EXISTS endeavours_user_sort_idx",
        # Recreate the 0005 mixed table exactly enough for its own downgrade.
        """CREATE TABLE endeavours (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            name varchar(80) NOT NULL,
            description text NOT NULL DEFAULT '',
            colour varchar(7) NOT NULL DEFAULT '#5ab9fc',
            sort_order integer NOT NULL DEFAULT 0,
            archived_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            parent_id uuid REFERENCES endeavours(id),
            kind varchar(16) NOT NULL DEFAULT 'endeavour',
            status varchar(16) NOT NULL DEFAULT 'active',
            priority smallint NOT NULL DEFAULT 0,
            due_at timestamptz,
            target_at timestamptz,
            times_per_week smallint,
            completed_at timestamptz,
            CONSTRAINT endeavours_colour_hex
                CHECK (colour ~ '^#[0-9a-fA-F]{6}$'),
            CONSTRAINT endeavours_kind_check CHECK (
                kind IN ('endeavour','goal','project','milestone','task',
                    'commitment')),
            CONSTRAINT endeavours_status_check
                CHECK (status IN ('active','paused','done')),
            CONSTRAINT endeavours_priority_check
                CHECK (priority BETWEEN 0 AND 3),
            CONSTRAINT endeavours_weekly_check
                CHECK (times_per_week IS NULL OR times_per_week BETWEEN 1 AND 7),
            CONSTRAINT endeavours_parent_check
                CHECK (parent_id IS NULL OR parent_id <> id))""",
        """INSERT INTO endeavours (
            id, user_id, name, description, colour, sort_order, archived_at,
            created_at, updated_at, kind, status, priority, parent_id,
            due_at, target_at, times_per_week, completed_at)
        SELECT id, user_id, name, description, colour, sort_order, archived_at,
            created_at, updated_at, 'endeavour', status, 0, NULL,
            NULL, NULL, NULL, NULL
        FROM endeavours_v6""",
        """INSERT INTO endeavours (
            id, user_id, name, description, colour, sort_order, archived_at,
            created_at, updated_at, parent_id, kind, status, priority,
            due_at, target_at, times_per_week, completed_at)
        SELECT id, user_id, name, description, '#5ab9fc', sort_order, archived_at,
            created_at, updated_at, parent_item_id, kind, status, priority,
            due_at, target_at, times_per_week, completed_at
        FROM endeavour_items_v6""",
        # Containers and standalone items share one root namespace in 0005.
        """UPDATE endeavours e
        SET name = left(e.name, 40) || ' (' || e.id::text || ')'
        WHERE e.archived_at IS NULL AND e.id IN (
            SELECT id FROM (
                SELECT id,
                    row_number() OVER (
                        PARTITION BY user_id,
                            COALESCE(parent_id, '"""
        + ZERO_UUID
        + """'::uuid),
                            lower(name)
                        ORDER BY (kind = 'endeavour') DESC, created_at, id
                    ) AS rn
                FROM endeavours WHERE archived_at IS NULL
            ) x WHERE rn > 1)""",
        """CREATE TABLE endeavour_links (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            from_id uuid NOT NULL REFERENCES endeavours(id) ON DELETE CASCADE,
            to_id uuid NOT NULL REFERENCES endeavours(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT endeavour_links_order_check CHECK (from_id < to_id),
            CONSTRAINT endeavour_links_pair_key UNIQUE (from_id, to_id))""",
        """INSERT INTO endeavour_links (id, user_id, from_id, to_id, created_at)
        SELECT id, user_id, from_id, to_id, created_at FROM endeavour_links_v6""",
        """CREATE TABLE commitment_checkins (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id integer NOT NULL DEFAULT 1
                REFERENCES owner_account(id) ON DELETE CASCADE,
            endeavour_id uuid NOT NULL REFERENCES endeavours(id) ON DELETE CASCADE,
            completed_on date NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT commitment_checkins_day_key
                UNIQUE (endeavour_id, completed_on))""",
        """INSERT INTO commitment_checkins (
            id, user_id, endeavour_id, completed_on, created_at)
        SELECT id, user_id, endeavour_id, completed_on, created_at
        FROM commitment_checkins_v6""",
        """CREATE UNIQUE INDEX endeavours_active_sibling_name_idx
        ON endeavours (
            user_id, COALESCE(parent_id, '"""
        + ZERO_UUID
        + """'::uuid),
            lower(name))
        WHERE archived_at IS NULL""",
        """CREATE INDEX endeavours_parent_sort_idx
        ON endeavours (user_id, parent_id, sort_order, lower(name))""",
        """CREATE INDEX endeavours_user_sort_idx
        ON endeavours (user_id, sort_order, lower(name))""",
        ("CREATE INDEX endeavour_links_user_idx ON endeavour_links (user_id, from_id)"),
        (
            "CREATE INDEX commitment_checkins_user_date_idx "
            "ON commitment_checkins (user_id, completed_on)"
        ),
        (
            "GRANT SELECT, INSERT, UPDATE, DELETE ON "
            "endeavours, endeavour_links, commitment_checkins TO hq_app"
        ),
        "DROP TABLE commitment_checkins_v6",
        "DROP TABLE endeavour_links_v6",
        "DROP TABLE endeavour_items_v6",
        "DROP TABLE endeavours_v6",
    ]:
        op.execute(sql)
