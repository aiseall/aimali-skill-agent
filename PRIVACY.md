# Privacy Policy — AI Maly Skill Agent

**Last updated**: 2026-06-11

## Data Collection

This plugin does **not** collect, store, log, or transmit any user data to external services.

## How It Works

AI Maly Skill Agent is an agent strategy plugin that runs entirely within the Dify platform. It:

1. Reads built-in skill definitions bundled inside the plugin package.
2. Matches user queries to relevant skills using keyword triggers.
3. Injects matched skill instructions into the LLM system prompt.
4. Delegates model invocation and tool calls to the Dify platform runtime.

All data processing happens within the Dify host environment. The plugin does not make any external network requests on its own.

## Data Accessed at Runtime

- **User query**: passed by the Dify platform to select relevant skills.
- **Built-in skill files**: packaged with the plugin, read-only.
- **Custom skill YAML**: configured by the Dify app builder in the agent settings.
- **Tool results**: returned by tools selected in the Dify workspace.

No data listed above is persisted, cached, or sent outside the Dify runtime.

## Third-Party Services

None. The plugin relies solely on the Dify platform's model and tool APIs. Any external API calls are initiated by tools configured by the Dify application operator, not by the plugin itself.

## Credentials

The plugin does not require, request, or store any API keys, tokens, or credentials.

## Contact

For privacy-related questions, please open an issue at the source repository.
