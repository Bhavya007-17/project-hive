# Test sets for the AI models

Goals and situations with known right answers. They score a model before it gets a job in Hive, and again when somebody wants to change the model.

| Folder | What it scores |
|---|---|
| `planner/` | The Executive's planner: does it turn a goal into a plan that fits the page and makes sense? |

- **Starts from:** [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai) 0.3.298 (MIT) and the [OpenAI library](https://github.com/openai/openai-python) 3.76.1 (Apache-2.0), which also speaks to the campus models.
- **Models:** those of the campus service ([ARC LLM API](https://docs.arc.vt.edu/ai/011_llm_api_arc_vt_edu.html)). Everybody uses their own key. A key never goes into the repository.
