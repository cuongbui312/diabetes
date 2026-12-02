-- Example OLAP queries on the star schema. Run by pipeline/05_load_star.py,
-- results saved to docs/olap_examples.md.
-- Every query below starts with a NAME comment line and a PURPOSE comment line.

-- name: Roll-up — readmission rate by discharge group (coarse level)
-- purpose: Quality manager: which discharge destinations have the highest readmission rate?
SELECT d.discharge_group,
       COUNT(*)                         AS encounters,
       ROUND(100 * AVG(f.readmit_30), 1) AS readmit_30_pct
FROM fact_encounter f
JOIN dim_discharge d USING (discharge_key)
GROUP BY d.discharge_group
ORDER BY readmit_30_pct DESC;

-- name: Drill-down — the same rate by detailed discharge disposition (top 8 by volume)
-- purpose: After the roll-up, open the largest group to see which destination drives it.
SELECT d.discharge_group, d.discharge_disposition,
       COUNT(*)                         AS encounters,
       ROUND(100 * AVG(f.readmit_30), 1) AS readmit_30_pct
FROM fact_encounter f
JOIN dim_discharge d USING (discharge_key)
GROUP BY ALL
ORDER BY encounters DESC
LIMIT 8;

-- name: Slice — HbA1c testing in patients with a primary circulatory diagnosis
-- purpose: Diabetes care lead: within one diagnosis group, is readmission lower when HbA1c was measured?
SELECT CASE WHEN f.a1c_result = 'Not measured' THEN 'Not measured' ELSE 'Measured' END AS hba1c,
       COUNT(*)                         AS encounters,
       ROUND(100 * AVG(f.readmit_30), 1) AS readmit_30_pct
FROM fact_encounter f
JOIN dim_diagnosis g USING (diagnosis_key)
WHERE g.diag_group = 'Circulatory'
GROUP BY 1
ORDER BY 1;

-- name: Dice — age group x admission source, emergency admissions only
-- purpose: Select a sub-cube on two dimensions at once.
SELECT p.age_group, a.admission_source_group,
       COUNT(*)                         AS encounters,
       ROUND(100 * AVG(f.readmit_30), 1) AS readmit_30_pct
FROM fact_encounter f
JOIN dim_patient   p USING (patient_key)
JOIN dim_admission a USING (admission_key)
WHERE a.admission_type_group = 'Emergency'
GROUP BY ALL
ORDER BY p.age_group, a.admission_source_group;

-- name: Pivot via bridge — readmission by drug class (encounters given that class)
-- purpose: Uses the medication bridge table (many-to-many).
WITH encounter_class AS (          -- one row per (encounter, drug class)
    SELECT DISTINCT b.encounter_id, m.drug_class
    FROM bridge_encounter_medication b
    JOIN dim_medication m USING (medication_key)
)
SELECT c.drug_class,
       COUNT(*)                          AS encounters,
       ROUND(100 * AVG(f.readmit_30), 1) AS readmit_30_pct
FROM encounter_class c
JOIN fact_encounter f USING (encounter_id)
GROUP BY c.drug_class
ORDER BY encounters DESC;
