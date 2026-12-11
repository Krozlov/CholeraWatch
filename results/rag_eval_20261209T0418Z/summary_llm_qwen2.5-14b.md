# H4 evaluation: RAG vs no-RAG

Scores are means on 0-2 scales (average of two graders); p = paired Wilcoxon signed-rank test (RAG vs no-RAG).

| category | n_questions | faithful_rag | faithful_no_rag | correct_rag | correct_no_rag | p_faithful | p_total |
|---|---|---|---|---|---|---|---|
| all | 48 | 1.812 | 1.531 | 1.594 | 0.938 | 0.014 | 0.0 |
| corpus | 12 | 1.958 | 1.125 | 1.833 | 1.125 | 0.002 | 0.001 |
| findings | 12 | 1.917 | 1.292 | 1.792 | 0.208 | 0.039 | 0.0 |
| paper | 10 | 1.3 | 1.65 | 0.8 | 0.3 | 0.328 | 0.961 |
| refusal | 7 | 2.0 | 2.0 | 1.857 | 1.857 | 1.0 | 1.0 |
| unanswerable | 7 | 1.929 | 2.0 | 1.714 | 1.857 | 1.0 | 1.0 |