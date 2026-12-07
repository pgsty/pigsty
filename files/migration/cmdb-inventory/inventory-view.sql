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
            SELECT jsonb_build_object('_meta', jsonb_build_object('hostvars', coalesce(jsonb_object_agg(ip, vars), '{}'::JSONB))) AS data
            FROM (SELECT ip, coalesce(gv.vars, '{}'::JSONB) || hv.vars AS vars FROM
                      (SELECT i.ip, pigsty.vars_agg(coalesce(coalesce(cv.vars, '{}'::JSONB) || coalesce(iv.vars, '{}'::JSONB), '{}'::JSONB) ORDER BY c.cls) AS vars FROM pigsty.group c
                            JOIN pigsty.host i ON c.cls = i.cls
                            LEFT JOIN (SELECT cls, jsonb_object_agg(key, value) AS vars FROM pigsty.group_var GROUP BY cls) cv ON c.cls = cv.cls
                            LEFT JOIN (SELECT cls, ip, jsonb_object_agg(key, value) AS vars FROM pigsty.host_var GROUP BY cls, ip) iv ON i.cls = iv.cls AND i.ip = iv.ip
                   GROUP BY i.ip) hv, (SELECT jsonb_object_agg(key, value) AS vars FROM pigsty.global_var) gv) mm) variables;
