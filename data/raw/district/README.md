# Public Bangladesh district cholera dataset (2017–2020)

## File

- `Model.data.AHC.xlsx` — 256 records, 64 districts × 4 years (2017–2020).
- Sheet `Data`: annual cholera counts are in `y1`; `Distirct` is district name and `Year` is observation year.
- Other columns are meteorological variables (`x1`–`x7`) and counts for other waterborne diseases (`y2`–`y5`).
- This is annual, not weekly, and does not support district-week forecasting.

## Provenance

Author repository: https://github.com/arman2018/waterborne-disease-in-Bangladesh-from-2017-2020

Article: Chowdhury & Rahman (2025), “Machine learning and spatio-temporal analysis of meteorological factors on waterborne diseases in Bangladesh,” PLOS Neglected Tropical Diseases, DOI: https://doi.org/10.1371/journal.pntd.0012800

The article describes district-level waterborne disease data from Bangladesh Environment Statistics 2020 (Bangladesh Bureau of Statistics / ECDS). Dataset download: https://raw.githubusercontent.com/arman2018/waterborne-disease-in-Bangladesh-from-2017-2020/main/Model.data.AHC.xlsx

## Use and limitations

- The workbook reports 73,606 cholera cases total for 2017–2020, matching the article.
- Use `y1` as annual district outcome; do not duplicate/disaggregate into weeks.
- Four years is a very small temporal sample. Hold-one-year-out scores are exploratory, not evidence of robust forecasting skill.
- Cite the article and original BBS statistics publication when reusing the data; verify the repository/article license before redistribution.
