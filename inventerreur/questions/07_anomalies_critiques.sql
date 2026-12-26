-- titre: Anomalies critiques à corriger
-- affichage: table
-- position: 16,0,24,8
SELECT a.entrepot_id, a.ligne, a.sku, a.code_regle, a.colonne, a.valeur, a.description
FROM qc_anomalies a
WHERE a.execution_id = (SELECT execution_id FROM qc_executions ORDER BY horodatage DESC LIMIT 1)
  AND a.severite = 'critique'
ORDER BY a.entrepot_id, a.ligne
