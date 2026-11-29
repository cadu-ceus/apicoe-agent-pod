# APICOE Agent Pod (local POC)

A small web app that runs on your computer. You upload a project's Business Requirements and three
AI agents turn them into APICOE delivery documents:

| Agent | Produces |
| --- | --- |
| Delivery Manager | APICOE Demand Form (only when you didn't upload one), project status report built from every role's outputs |
| Functional Analyst | Detailed Functional Specifications (Word), Swagger / OpenAPI 3.0.3 files (YAML), API Mapping file (Excel: Apigee to microservice to SOR, plus field mapping) |
| Apigee Developer | Proxy deployment guide (Word) for a human Apigee developer. It never deploys anything. |

Agents post questions in the **Questions** tab. Answer what you can. Anything you leave unanswered
(or mark "Let the agent assume") becomes an entry in the **Assumptions register**, which is written
into every document and the Excel file, and can be confirmed or rejected in the app.

## Run it

You need Python 3.10 or newer and either an Anthropic API key or a Claude Pro/Max plan with Claude Code installed (see below).

macOS / Linux:

```bash
./run.sh
```

Windows:

```bat
run.bat
```

The first run creates `.env` from `.env.example` and stops. Put your key in `.env`:

```
ANTHROPIC_API_KEY=sk-ant-...
```

Run the script again and open http://localhost:8000.

To click through the app without spending tokens, set `MOCK_LLM=1` in `.env`. Documents are then filled
with placeholder text.

## How to use it

To try it quickly, use the fictional sample inputs in [`samples/`](samples/).


1. Create a project.
2. **Inputs:** upload the Business Requirements (Word or PDF). Add the APICOE Demand Form and the SOR
   API specifications (OpenAPI, WSDL, PDF, Excel) if you have them. For the Apigee Developer alone you
   can upload your own Swagger and API Mapping files instead.
3. **Agents:** click "Ask questions" on an agent, then answer them in the **Questions** tab.
4. Generate documents. The Functional Analyst's "Generate all three" runs DFS, then Swagger, then API
   Mapping, each built on the previous one. The Apigee Developer then works from those.
5. **Documents:** download the files. Each run creates a new version (v1, v2, ...).
6. Run the Delivery Manager's project report at any time for a summary across all roles.

All project data stays on your computer in `data/projects/<project>/`.

## Models and providers

Open **Settings** in the app to choose, per agent, the provider, the model and the effort level.
The default is Anthropic's `claude-opus-5-5` for all three agents. Any Claude model ID works, such as
`claude-sonnet-5-5` (faster and cheaper) or `claude-haiku-5-5`. Defaults can also be set in `.env`.

### Using your Claude Pro or Max plan instead of an API key (personal testing)

The `claude_code` provider runs the agents through the Claude Code CLI on your computer, which signs in
with your Claude subscription, so you don't need an API key. Usage counts against your plan's limits,
and it only works on your own machine, so use the API key for anything shared with the team.

Setup on a Mac:

1. Install Claude Code: `curl -fsSL https://claude.ai/install.sh | bash` (or `brew install --cask claude-code`).
2. Run `claude` once in Terminal and sign in with your Claude account (choose the subscription login).
3. In `.env`, set `LLM_PROVIDER=claude_code` (you can leave `ANTHROPIC_API_KEY` empty), then run `./run.sh`.
   You can also switch any single agent to `claude_code` in the Settings panel.

The app runs Claude Code with no tools, no MCP servers and none of your Claude Code settings, so the agents
only read the inputs you upload and write documents. If `claude` isn't on the app's PATH, set
`CLAUDE_CODE_BIN` in `.env` to its full path (find it with `which claude`). Long documents can take several
minutes per run.

### Adding other providers

The model layer is pluggable. Anthropic is the primary provider (`app/providers/anthropic_provider.py`).
To add another provider, create a module in `app/providers/` with a
`call_json(model, system, user_content, schema, effort, max_tokens) -> dict` function that returns JSON
matching the schema, and register it in `PROVIDERS` in `app/providers/__init__.py`. It then appears in
the Settings panel.

## Using your own templates

Document structure lives in `templates/`, so you can match your APICOE templates without changing code:

- `demand_form.yaml`, `dfs.yaml`, `apigee_guide.yaml`, `status_report.yaml`: the sections, in order,
  with guidance for the agent. Edit headings and guidance to match your forms.
- `api_mapping.yaml`: the columns of the API Mapping and Field Mapping sheets.
- `templates/docx/`: optionally drop a Word file named like the template (for example `dfs.docx`) and the
  output is written into a copy of it, keeping your cover page, headers, footers and styles.

## Project layout

```
app/
  main.py          web server and API
  agents.py        the three agents: prompts, tasks, context and assumption tracking
  providers/       pluggable model providers (Anthropic by default)
  render.py        Word, Excel and YAML writers
  extract.py       reads Word, PDF, Excel and text inputs
  store.py         projects saved as folders under data/
  settings.py      per-agent model settings
  static/index.html  the browser UI
templates/         document templates (swap in your own)
```

## Limits of this POC

- Single user, no sign-in, runs only on your machine.
- One agent runs at a time per project; a long document can take a few minutes.
- Very large inputs (hundreds of pages) are sent whole; split them if a run fails for length.
- Outputs are drafts for human review.
