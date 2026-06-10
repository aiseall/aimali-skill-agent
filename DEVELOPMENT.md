# Development Notes

Plugin type: Agent Strategy

Entry points:

- `manifest.yaml`
- `provider/aimali_skill_agent.yaml`
- `strategies/skill_agent.yaml`
- `strategies/skill_agent.py`

Runtime:

- Python 3.12
- `dify_plugin==0.7.1`
- `pyyaml`
- `pydantic`

Main flow:

1. Load built-in skills from `skills/*/SKILL.md`.
2. Load optional custom skills from the `custom_skills` YAML parameter.
3. Match skills against the user query with trigger keywords.
4. Inject active skill playbooks into the system prompt.
5. Invoke the selected LLM with optional Dify tools.
6. Loop over tool calls until the model completes or the iteration limit is reached.
