# Presentation outline (10 slides, ~12 minutes)

Each slide gives the title to show, the figure or content to put on it, and one line for the
speaker. Figures are in `viz/figures/`.

| # | Slide title | Content | Speaker line |
|---|---|---|---|
| 1 | Which diabetic inpatients come back within 30 days? | Problem statement + 3 personas | "Three users, three decisions." |
| 2 | 101,766 encounters, 130 hospitals, 10 years | Dataset facts; what is missing (no hospital id, no location, weight 97% missing) | "Good coverage, but known gaps." |
| 3 | From raw CSV to a star schema | Data lake zones → integration → cleaning → DuckDB star (`docs/star_schema.md`) | "2,426 rows removed, every rule logged." |
| 4 | Can we trust the variables? | `fig1_missingness_quality.png` | "Drop weight; Missing category for payer and specialty, confirmed by MICE." |
| 5 | HbA1c testing helps in some diagnoses, not all | `fig2_readmission_diag_hba1c.png` | "Respiratory, diabetes, injury: OR 0.60–0.80. Circulatory: none." |
| 6 | Robust risk factors | `fig3_forest_plot.png` | "Prior admissions and discharge to a facility survive every method." |
| 7 | Does changing medication help? | `fig4_love_plot_treatment.png` | "After balancing confounders: OR 0.97 (0.91–1.04), no clear link." |
| 8 | Whom to flag at discharge | `fig6_risk_calibration.png` | "Well calibrated, AUC 0.66; top 20% catches 36% of readmissions." |
| 9 | Live dashboard | Demo of `streamlit run dashboard/app.py`: tab Readmission hotspots, then tab HbA1c testing | "Hotspots tab: where nurses help most. HbA1c tab: where testing is rare and where it goes with fewer readmissions." |
| 10 | **Call to action** | `fig7_story_slide.png` | "Patients with 2+ prior admissions: 14% of encounters, 27% of readmissions. Approve a transition-nurse protocol for them and a pilot of routine HbA1c testing." |

Back-up slides: power analysis table (`results/power_subgroups.csv`), GEE vs naive SEs
(`results/correlated_summary.csv`), limitations (report section 6).
