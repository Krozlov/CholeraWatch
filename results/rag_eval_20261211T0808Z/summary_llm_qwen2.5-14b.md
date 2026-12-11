# H4 evaluation: RAG vs no-RAG

Scores are means on 0-2 scales; p = paired Wilcoxon signed-rank test (RAG vs no-RAG).

| category | n_questions | faithful_rag | faithful_no_rag | correct_rag | correct_no_rag | p_faithful | p_total |
|---|---|---|---|---|---|---|---|
| all | 104 | 1.827 | 1.558 | 1.779 | 1.087 | 0.0 | 0.0 |
| corpus | 16 | 2.0 | 1.438 | 2.0 | 1.375 | 0.003 | 0.004 |
| findings | 22 | 1.773 | 1.318 | 1.773 | 0.409 | 0.038 | 0.001 |
| forecast | 6 | 1.833 | 1.833 | 2.0 | 1.167 | 1.0 | 0.125 |
| paper | 20 | 1.6 | 1.65 | 1.5 | 0.8 | 0.705 | 0.09 |
| paraphrase | 20 | 1.85 | 1.3 | 1.8 | 1.1 | 0.005 | 0.003 |
| refusal | 10 | 2.0 | 2.0 | 1.7 | 1.7 | 1.0 | 1.0 |
| unanswerable | 10 | 1.9 | 2.0 | 1.9 | 2.0 | 1.0 | 1.0 |