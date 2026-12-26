-- titre: Règles non conformes au dernier contrôle
-- affichage: row
-- position: 9,0,12,7
SELECT code_regle AS regle, nb_anomalies
FROM qc_resultats_regles
WHERE execution_id = (SELECT execution_id FROM qc_executions ORDER BY horodatage DESC LIMIT 1)
  AND nb_anomalies > 0
ORDER BY nb_anomalies DESC
