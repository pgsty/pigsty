CREATE OR REPLACE VIEW pigsty.inventory AS
    -- Older databases merge host overrides into each group's defaults in pigsty.host_config.
    WITH host_config AS (
        SELECT h.ip,
               pigsty.vars_agg(coalesce(g.vars, '{}'::jsonb) ORDER BY g.priority, h.cls COLLATE "C") ||
               pigsty.vars_agg(coalesce(v.vars, '{}'::jsonb) ORDER BY h.ctime, h.cls COLLATE "C") AS vars
        FROM pigsty.host h
        LEFT JOIN (SELECT cls, jsonb_object_agg(key, value) AS vars,
                          coalesce(max(CASE WHEN key = 'ansible_group_priority' AND trim(value #>> '{}') ~ '^[+-]?[0-9]+$'
                                            THEN (value #>> '{}')::numeric END), 1) AS priority
                   FROM pigsty.group_var GROUP BY cls) g USING (cls)
        LEFT JOIN (SELECT cls, ip, jsonb_object_agg(key, value) AS vars
                   FROM pigsty.host_var GROUP BY cls, ip) v USING (cls, ip)
        GROUP BY h.ip
    )
    SELECT groups.data || hosts.data || variables.data AS text
    -- Keep the historical meta child when there are declared groups.
    FROM (SELECT jsonb_build_object('all', jsonb_build_object('children',
                     coalesce('["meta"]'::JSONB || jsonb_agg(cls), '[]'::JSONB))) AS data
          FROM pigsty.group) groups,
         (SELECT coalesce(jsonb_object_agg(g.cls, jsonb_build_object('hosts', coalesce(h.hosts, '[]'::JSONB))), '{}'::JSONB) AS data
          FROM pigsty.group g
          LEFT JOIN (SELECT cls, jsonb_agg(host(ip)) AS hosts FROM pigsty.host GROUP BY cls) h USING (cls)) hosts,
         (
            SELECT jsonb_build_object('_meta', jsonb_build_object('hostvars',
                       coalesce(jsonb_object_agg(h.ip, g.vars || h.vars), '{}'::JSONB))) AS data
            FROM host_config h
            CROSS JOIN (SELECT coalesce(jsonb_object_agg(key, value), '{}'::JSONB) AS vars FROM pigsty.global_var) g
         ) variables;
