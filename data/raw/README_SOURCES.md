# Raw data sources

Raw files are kept exactly as downloaded, except the GloFAS extract: it was aggregated from daily to weekly values in the browser during download, as noted below. Nothing in this folder is ever modified by the code.

| Folder / file | What it is | Coverage | Source | Used? |
|---|---|---|---|---|
| `figshare_monir2026/weekly_cholera_climate.csv` | **Target series.** Weekly culture-confirmed *V. cholerae* cases at icddr,b Dhaka Hospital (Diarrhoeal Disease Surveillance System, 2% systematic sample), with weekly Dhaka mean/max/min temperature, rainfall, relative humidity, sea-level pressure | 1,492 consecutive weeks, 1996-01-01 to 2024-07-29 | Monir MM *et al.* (2026). *Genomic Evolution and Climate Related Drivers of Cholera Surges in Dhaka Bangladesh between 1996 and 2024* [Dataset]. Figshare. https://doi.org/10.6084/m9.figshare.31524835 | Yes |
| `figshare_monir2026/cholera_cases_monthly.csv` | Official monthly totals, same surveillance system | 1996-01 to 2024-03 | same | Cross-check only (weekly vs monthly yearly totals agree within 1.8%) |
| `figshare_monir2026/pathogen_serotype_data.csv` | Yearly isolates by serotype (Ogawa / Inaba / O139) | 1996-2024 | same | Yes (previous year's serotype mix) |
| `figshare_monir2026/circulating_strains.csv`, `climate_cholera_lineage_yearly.csv` | Yearly genomic lineages and yearly climate summaries | 2004-2024 | same | No: yearly, starts 2004 |
| `figshare_monir2026/dhaka_cholera_cases_area_year_groups.csv`, `Total_cases_years_cholera_dhaka.csv` | Cases by Dhaka area (thana) per year | 1996-2024 | same | No: yearly, no weekly area split |
| `noaa_psl/noaa_psl_nino34_anom.data` | Niño 3.4 SST anomaly, monthly | 1948-2026 | NOAA PSL, https://psl.noaa.gov/data/correlation/nina34.anom.data | Yes (lag >= 2 months) |
| `noaa_psl/noaa_psl_oni.data` | Oceanic Niño Index, monthly | 1950-2026 | NOAA PSL, https://psl.noaa.gov/data/correlation/oni.data | Yes (lag >= 3 months) |
| `noaa_psl/noaa_psl_dmi_had_long.data` | Indian Ocean Dipole Mode Index (HadISST), monthly | 1870-2026 | NOAA PSL, https://psl.noaa.gov/gcos_wgsp/Timeseries/Data/dmi.had.long.data | Yes (lag >= 2 months) |
| `glofas_openmeteo/glofas_river_discharge_weekly.csv` | GloFAS v4 river discharge (m3/s) for the Brahmaputra at Bahadurabad, Ganges at Hardinge Bridge, upper Meghna near Bhairab | weekly, 1997-01 to 2024-12 (1996 not available) | Open-Meteo Flood API (Copernicus GloFAS reanalysis), https://open-meteo.com/en/docs/flood-api | Yes |

All Figshare files match the MD5 checksums published by Figshare. The GloFAS file was requested as daily values and averaged into Monday-start weeks (the same weeks as the cholera data) during download; the grid cells were chosen as the highest-discharge cell near each gauging station.

## Why weekly data

The Figshare deposit above contains the icddr,b Dhaka surveillance series at **weekly** resolution for **1996-2024**: 1,492 observations. Weekly cholera counts are strongly autocorrelated (lag-1 autocorrelation 0.84), and monthly totals average this short-term signal away. Other Bangladesh series checked but not usable: the WHO Global Health Observatory has yearly national counts only, the IEDCR/icddr,b national sentinel surveillance (2014-2021) is published only as summaries, and WHO EWARS bulletins for the Cox's Bazar camps are PDF reports of a different population.

## Licences / citation

Cite the Figshare dataset (Monir *et al.*, 2026) and the paper it accompanies when using the cholera data; NOAA PSL data are public domain; GloFAS data are provided by the Copernicus Emergency Management Service (CC BY 4.0) via Open-Meteo (CC BY 4.0).
