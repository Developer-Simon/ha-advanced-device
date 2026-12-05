# AI disclaimer

## How this project was built

Large parts of this integration &mdash; source code, tests, documentation and
release tooling &mdash; were written with the help of an AI coding assistant:

- **Assistant:** Claude (Anthropic), used through **Claude Code**.
- **Human author and maintainer:** [@Developer-Simon](https://github.com/Developer-Simon),
  who reviews every change and is responsible for what ships.

AI assistance does not lower the bar: every line is read, tested against the
`custom_components/advanced_device/core/` test suite (`tests/core`), and
validated by hassfest and HACS before a release is tagged. If you find a bug,
it is the maintainer's bug, not the model's.

## Contributing: disclose your AI use

If you open a pull request, **you must state which AI tool(s), if any, assisted
with the code** &mdash; in the PR description. This is a hard requirement, not a
preference.

- Name the assistant and interface, e.g. "Claude Code", "GitHub Copilot",
  "ChatGPT", "Cursor", "local Llama 3", or "none &mdash; hand-written".
- Roughly say what it did: full drafting, autocomplete only, test generation,
  refactor, docs.
- Add a commit trailer when a model did substantive work, so it is visible in
  `git log`:

  ```
  Assisted-by: Claude (Anthropic) via Claude Code
  ```
