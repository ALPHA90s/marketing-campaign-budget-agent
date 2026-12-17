# Token usage and cost report

Source: the final full-dataset run of `python code/main.py`, which produced the submitted `output.csv`.

| Item | Value |
| --- | --- |
| Requests in the run | 500 |
| Model providers and model names used | None |
| Model calls | 0 |
| Input tokens | 0 |
| Output tokens | 0 |
| Total tokens | 0 |
| Average tokens per request | 0 |
| Estimated total cost | $0.00 |
| Estimated cost per request | $0.00 |
| Run time | 5.9 seconds |

The agent is deterministic Python code: it reads the SQLite reports, applies the as_of cutoff, computes metrics, allocates budget and fills templates for creative and test proposals. It makes no model calls, so the run has no token usage, no API cost and no nondeterminism.

An AI chat assistant was used while building the solution. That use is recorded in `log.txt` and is not part of this run.
