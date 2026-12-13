# H4 evaluation: RAG vs no-RAG

Scores are means on 0-2 scales; p = paired Wilcoxon signed-rank test (RAG vs no-RAG).

| category | n_questions | faithful_rag | faithful_no_rag | correct_rag | correct_no_rag | p_faithful | p_total |
|---|---|---|---|---|---|---|---|
| all | 104 | 1.846 | 1.625 | 1.788 | 1.01 | 0.001 | 0.0 |
| corpus | 16 | 1.875 | 1.562 | 1.875 | 1.312 | 0.059 | 0.028 |
| findings | 22 | 1.818 | 1.409 | 1.818 | 0.409 | 0.029 | 0.0 |
| forecast | 6 | 1.833 | 1.833 | 2.0 | 0.5 | 1.0 | 0.031 |
| paper | 20 | 1.75 | 1.65 | 1.7 | 0.7 | 0.516 | 0.005 |
| paraphrase | 20 | 1.8 | 1.45 | 1.75 | 1.05 | 0.035 | 0.008 |
| refusal | 10 | 2.0 | 2.0 | 1.7 | 1.7 | 1.0 | 1.0 |
| unanswerable | 10 | 2.0 | 2.0 | 1.8 | 2.0 | 1.0 | 0.5 |