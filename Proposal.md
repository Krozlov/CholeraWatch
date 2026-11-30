\# CholeraWatch



\*\*Forecasting Flood-Driven Cholera Risk with Machine Learning and an LLM Decision-Support Layer\*\*



Authors:

\- Stefan Luciano Kencana - 2802521314

\- Lyonel Judson Saputra - 2802505853



---



\## 1. Problem



| Main Problem | Details and Solution |

|---|---|

| 2.9 million cases a year in endemic countries | Cases are under-reported and detected late |

| Dirty water and no sanitation | Sanitation infrastructure is missing, so waste contaminates the environment |

| Past studies use yearly counts, one city, random data splits | Random splits leak future information into training, so accuracy is inflated |

| Planners lack clear district-level early-warning tool | Models are black boxes, so planners don't trust them |



> Note: the slide pairs the left and right columns visually as boxes; the row pairing above follows the slide's top-to-bottom order of the details column and may not be a strict one-to-one mapping.



---



\## 2. Related Work



\### Climate and cholera

\- \*\*Hashizume et al. (2008):\*\* high and low rainfall raised cases at multi-week lags in Dhaka

\- \*\*Shackleton et al. (2023):\*\* rain drives the monsoon peak, temperature the summer peak

\- \*\*Carrel et al. (2010):\*\* flood protection did not mean fewer cases



\### Forecasting and ML

\- \*\*Daisy et al. (2020):\*\* SARIMA with rain and temperature improved Dhaka forecasts

\- \*\*Kruger et al. (2022):\*\* random forest risk map from one survey year

\- \*\*Chowdhury \& Rahman (2025):\*\* XGBoost best, but yearly data and random split



\### Explainable AI and LLMs

\- \*\*Lundberg \& Lee (2017):\*\* SHAP explains each prediction

\- \*\*Lewis et al. (2020):\*\* RAG grounds LLM answers in documents

\- \*\*Xu et al. (2025):\*\* retrieval cut hallucinations by over 40%



---



\## 3. How We Compare with Existing Work



\### Best reported results



\*\*Daisy et al. (2020): SARIMA, Dhaka. Lower error is better.\*\*



| Group (x-axis) | No lead time | Climate, 1-month lead |

|---|---|---|

| 1.0 | 16.2 | 14.7 |

| 2.0 | 13.2 | 11.0 |



> Note: the chart's x-axis is labeled only "1.0" and "2.0" and the metric isn't named on the slide.



\- \*\*Chowdhury \& Rahman (2025):\*\* XGBoost best, no figures given

\- \*\*Xu et al. (2025):\*\* retrieval cut hallucinations by over 40%



\### How we aim to be stronger

\- District-level data across Bangladesh

\- Time-based validation at several lead times

\- Ablation test: do flood and climate features help?

\- Forecast ranges, not a single number

\- Cited LLM explainer and World Bank overlay



---



\## 4. Research Questions



| ID | Focus | Question |

|---|---|---|

| RQ1 | Drivers | How are rain, floods and heat linked to district cholera cases, and at what lags? |

| RQ2 | Prediction | Do these features beat a seasonal baseline 1, 2 and 4 weeks ahead? |

| RQ3 | Trust | Does an AI that retrieves sources explain forecasts better than one that does not? |

| RQ4 | Policy | Do high-risk districts overlap with World Bank flood programs such as RIVER? |



\### What we will build

1\. \*\*Forecast model\*\*

&nbsp;  - District-level risk

&nbsp;  - Rain, flood and heat data

&nbsp;  - Forecast ranges shown

2\. \*\*Web dashboard\*\*

&nbsp;  - Risk map and trends

&nbsp;  - Key drivers and what-if tool

&nbsp;  - World Bank investment overlay

3\. \*\*AI explainer\*\*

&nbsp;  - Plain-language summaries

&nbsp;  - Answers cite real sources

&nbsp;  - Guardrails against made-up facts



---



\## 5. Why Is It Important?



\- Early warning, clean water and sanitation to the right places

\- Fills gaps: finer time data, fair testing, and forecasting joined with a source-backed AI

\- Non-experts can explore this disease

\- Checks if flood matches predicted risk



---



\## 6. Methodology



1\. Collect data: cases, rain, temperature, flood, population, news

2\. Preprocess data, combine the dataset into one table

3\. Build features (lagged rain, flood, season, past cases)

4\. Train models: SARIMA baseline, random forest, XGBoost

5\. Validate with time-based splits at 1, 2 and 4 weeks ahead

6\. Explain results with SHAP and an LLM

7\. Show everything in a dashboard



---



\## 7. Datasets and Preprocessing



| Domain | Candidate source | Preprocessing target |

|---|---|---|

| Cholera / AWD cases | DGHS/IEDCR, icddr,b, BBS | District-week counts + case-definition flag |

| Rainfall | CHIRPS, ERA5 | District mean, weekly sums and anomalies |

| Temperature, humidity | ERA5 | District mean, weekly mean, anomalies |

| Flood extent | GloFAS, Sentinel-1 | % of district area flooded per week |

| Population, WASH | WorldPop, DHS/MICS | Density and access per district |

| News / reports | WHO, ReliefWeb, news | Zero-shot tags to weekly counts |



\*\*Fallback if health data are delayed:\*\* clearly labeled semi-synthetic data, never presented as real surveillance.



---



\## 8. Features and Time-Aware Validation



\### Features built

\- Rainfall sums, lags 1-8 weeks

\- Flood extent and temperature/humidity anomalies

\- Season flags: pre-monsoon, monsoon, post-monsoon

\- Prior-period cases

\- Population density, WASH access

\- Weekly outbreak-news count



\### Rolling-origin (expanding window) validation

Diagram: three rows, each with a growing \*\*Train\*\* block followed by a \*\*Test (1, 2, 4 weeks ahead)\*\* block.



No random shuffling. Ablation with and without flood and climate features tests H1.



---



\## 9. Testing Scenario: How We Validate



\*\*Time-based testing:\*\* Train on the past, test on unseen future weeks (1, 2, 4 ahead). No random shuffling.



\*\*Metrics:\*\* MAE and RMSE; outbreak flags scored with precision, recall, F1 and PR-AUC.



| Hypothesis | Test |

|---|---|

| H1 | \*\*Ablation:\*\* with vs without flood and climate features |

| H2 | \*\*Models:\*\* SARIMA vs random forest vs XGBoost, same splits |

| H3 | \*\*Drivers:\*\* SHAP and lag plots; rainfall at 0-8 weeks? |

| H4 | \*\*LLM:\*\* RAG vs no retrieval on 40-60 questions, two raters |



---



\## 10. Models, Metrics and Uncertainty



| Tier | Models |

|---|---|

| Baselines | Seasonal naive; SARIMA with lead-time climate terms |

| Primary | Random forest; XGBoost |

| Optional | LSTM or temporal fusion transformer; neighbor-district features |



| Metric / method | Purpose |

|---|---|

| MAE, RMSE | Forecast error |

| Precision, recall, F1, PR-AUC | Outbreak flag |

| SHAP + lag plots | Drivers (H3) |

| Quantile / conformal | Uncertainty ranges |



---



\## 11. LLM Layer and Dashboard



\*\*Pipeline:\*\*



1\. \*\*Forecast output:\*\* district, risk, top SHAP drivers, uncertainty

2\. \*\*Hybrid retrieval:\*\* WHO, World Bank and paper corpus; dense + sparse

3\. \*\*Cited explanation:\*\* answers only from retrieved context



\*\*Dashboard pages:\*\* Risk map, Trends, Drivers, Scenario tool, Investment overlay, Ask-the-data chat



\*Decision support only, not medical or official guidance. H4: RAG vs no-retrieval on 40-60 questions.\*



---



\## 12. Limits and Expected Results



\### Limits

\- Cholera is under-reported

\- The data is quite limited

\- Decision support only, not official guidance



\### Expected results

\- Predicted cholera spread based on the factors

\- Forecast benchmark by comparing predicted to actual result

\- Open code and working dashboard

\- Research paper



---



\## 13. Closing Statement



CholeraWatch combines climate, flood and health data to forecast where cholera risk will rise in Bangladesh, and explains why in plain language. We will test three models, explain the results with SHAP and a source-based AI, and deliver a working dashboard, open code and a research paper. It supports public health planners and does not replace them.



---



\## 14. References



\- Ali et al. (2012). Bull. WHO

\- Ali et al. (2015). PLOS NTD

\- Asadgol et al. (2020). Environ. Sci. Pollut. Res.

\- Breiman (2001). Machine Learning

\- Campbell et al. (2020). Int. J. Environ. Res. Public Health

\- Carrel et al. (2010). Environmental Health

\- Chen \& Guestrin (2016). KDD

\- Chowdhury \& Rahman (2025). PLOS NTD

\- Daisy et al. (2020). J. Water and Health

\- Das et al. (2023). Scientific Reports

\- Feldman et al. (2026). arXiv

\- Funk et al. (2015). Scientific Data

\- Hashizume et al. (2008). Epidemiology

\- Hashizume et al. (2010). Epidemiology

\- Hersbach et al. (2020). Q. J. R. Meteorol. Soc.

\- Khanam et al. (2025). BMJ Global Health

\- Kruger et al. (2022). PLOS Global Public Health

\- Lewis et al. (2020). NeurIPS

\- Lundberg \& Lee (2017). NeurIPS

\- Qadri et al. (2015). The Lancet

\- Reiner et al. (2012). PNAS

\- Shackleton et al. (2023). BMC Infect. Dis.

\- \*The association between cholera and weather\* (2025). medRxiv, preprint

\- World Bank (2022, 2025). Press releases

\- World Health Organization (2026). Epidemiological update #33

\- Wu et al. (2018). Environment International

\- Xu et al. (2025). Frontiers in Public Health

\- Yin et al. (2019). EMNLP-IJCNLP



\*Full references with titles and DOIs are in Section 10 of the proposal.\*

