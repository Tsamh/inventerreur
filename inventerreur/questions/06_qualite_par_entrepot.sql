-- titre: Qualité et ruptures par entrepôt
-- affichage: table
-- position: 9,12,12,7
SELECT entrepot_id, ville, score_qualite, lignes_en_anomalie, articles_sous_seuil, articles_en_rupture,
       ROUND(valeur_stock) AS valeur_stock_fcfa
FROM qc_entrepots
WHERE execution_id = (SELECT execution_id FROM qc_executions ORDER BY horodatage DESC LIMIT 1)
ORDER BY score_qualite
