-- titre: Anomalies par jour et par sévérité
-- affichage: bar
-- position: 3,12,12,6
SELECT DATE(e.horodatage) AS jour, a.severite, COUNT(*) AS anomalies
FROM qc_anomalies a
JOIN qc_executions e ON e.execution_id = a.execution_id
GROUP BY DATE(e.horodatage), a.severite
ORDER BY jour
