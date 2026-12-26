-- titre: Score qualité du dernier contrôle (%)
-- affichage: scalar
-- position: 0,0,6,3
SELECT score_qualite
FROM qc_executions
ORDER BY horodatage DESC
LIMIT 1
