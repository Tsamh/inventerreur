-- titre: Évolution du score qualité
-- affichage: line
-- position: 3,0,12,6
SELECT horodatage, score_qualite
FROM qc_executions
ORDER BY horodatage
