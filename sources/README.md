# Documents the chatbot answers from

Every file here is chunked, embedded and indexed into ChromaDB by `python chatbot.py --build-index` (`cholerawatch/llm/rag.py`).

| File | Content |
|---|---|
| `who_cholera_factsheet.md` | WHO cholera fact sheet |
| `bangladesh_cholera_epidemiology.md` | cholera in Bangladesh: seasons, risk factors, surveillance |
| `das2023_vibrio_cholerae_bangladesh_2000_2021.pdf` | Das et al. (2023), icddr,b hospital surveillance 2000-2021 |
| `worldbank_river_project.md` | World Bank RIVER project summary |
| `cholerawatch_findings.md` | this project's results, written by `python scripts/build_findings_source.py` |

Rebuild `cholerawatch_findings.md` and the index after re-running the pipeline.
