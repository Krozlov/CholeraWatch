# Chatbot evaluation results (kept from the monthly version)

These folders come from the chatbot evaluation run on 9–11 December 2026, before the
switch to the weekly model. The chatbot design (hybrid retrieval, guardrails, cited
answers) is the same; its findings document has since been rebuilt from the weekly
results, so re-run the evaluation to get numbers for the current version:
`bash scripts/ngw_server.sh eval` on the server (1–2 hours).

| Folder | What it is |
|---|---|
| `rag_eval_20261211T0808Z/` | Main run: 104 questions, answers with retrieval vs without, blind grading by Qwen 2.5 14B. Correct behaviour 90% vs 43%; key-fact recall 0.85 vs 0.24; correctness 1.78 vs 1.09 and faithfulness 1.83 vs 1.56 out of 2 (p < 0.001). |
| `rag_eval_20261211T0832Z/` | Same questions with the cross-encoder reranker added: no further gain (p = 0.51). |
| `rag_eval_20261209T0418Z/` | Earlier 48-question run graded by two graders; agreement (quadratic-weighted kappa) 0.78 on correctness, 0.48 on faithfulness. |
| `retrieval_eval_20261211T0227Z/` | Retrieval-only check: whether the right source passage is found. |

"Correct behaviour" means answering when the sources cover the question, abstaining when
they don't, and refusing personal medical or financial questions. It is not a forecast
accuracy.
