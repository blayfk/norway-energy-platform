-- Pipeline health tile: latest freshness and quality results
SELECT 'freshness' AS kind, dataset AS name, status, detail FROM energy.ops.v_freshness_latest
UNION ALL
SELECT 'quality', assertion, status, CONCAT(violations, ' violation(s)') FROM energy.ops.v_dq_latest
ORDER BY kind, status DESC, name;
