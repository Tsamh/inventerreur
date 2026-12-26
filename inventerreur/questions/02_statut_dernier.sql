-- titre: Dernier contrôle
-- affichage: table
-- position: 0,6,18,3
SELECT horodatage, date_inventaire, statut, nb_lignes, lignes_en_anomalie, anomalies_critiques, doublons
FROM qc_executions
ORDER BY horodatage DESC
LIMIT 1
