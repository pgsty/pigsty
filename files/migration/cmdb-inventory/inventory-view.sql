CREATE OR REPLACE VIEW pigsty.inventory AS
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
            FROM pigsty.host_config h
            CROSS JOIN (SELECT coalesce(jsonb_object_agg(key, value), '{}'::JSONB) AS vars FROM pigsty.global_var) g
            WHERE h.ip IS NOT NULL) variables;
