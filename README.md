# Useful Plugins for Codex and Claude Code

This repository is a plugin marketplace that works with **both Codex and Claude Code**.
The plugins share one source tree — the same skills and scripts run on either host;
only the thin manifest/marketplace wrapper files differ. Add the marketplace once for
your tool of choice, then install any plugin listed here.

## Install

Requires:

- Codex CLI or Claude Code CLI
- Python 3.8 or newer for plugins that bundle Python scripts (standard library only)

### Codex

Add this marketplace:

```bash
codex plugin marketplace add nvkris123/ai-plugins
```

Open the Codex plugin browser:

```bash
codex
/plugins
```

Choose the **Useful AI Plugins** marketplace, then install and enable the plugin you want.

### Claude Code

Add this marketplace:

```bash
claude plugin marketplace add nvkris123/ai-plugins
```

Install a plugin:

```bash
claude plugin install amazon-spending-analyzer@ai-plugins
```

Or browse interactively from inside Claude Code with `/plugin`. Skills are namespaced
by plugin, e.g. `amazon-spending-analyzer:amazon-orders-ingest`.

## Available Plugins

### Amazon Spending Analyzer

Analyze your Amazon order data locally.

Amazon Spending Analyzer turns Amazon's order-history export into categorized,
year-by-year files you can query or visualize. It links purchases back to
Amazon product pages when possible, separate orders into one file per year, and
optionally build a dashboard for exploring your spending patterns.

The plugin is designed to be token-efficient. Deterministic work is handled by
bundled Python scripts, and LLM tokens are used only for more ambiguous tasks,
such as resolving categories that cannot be inferred reliably from the export
alone.

#### Getting Your Amazon Order Data

The first step is to get access to your purchase history from Amazon. This is
unfortunately a manual process. Amazon does not make order-history exports
especially easy to retrieve. As of this plugin's publication, the process to
get access to your history is as follows:

1. Go to your Amazon.com account.
2. Go to **Account & Lists** -> In the dropdown click **Your Account** -> **Account**.
3. Scroll to the bottom and within **Manage Your Data** click **Request Your Data**.
4. In the box **Your orders** click **Submit Request**.

Amazon usually takes about a day to prepare the export. When it is ready, Amazon
sends ypu an email with a link to a large zip file with many confusing files inside it.
Unzip that file, then point this plugin at the unzipped folder. The plugin handles the cleanup,
categorization, yearly splitting, and dashboard generation.

It can:

- ingest an Amazon order-history export folder
- categorize purchases across your order history
- link rows back to Amazon product description pages when possible
- split orders into one categorized CSV file per year
- generate a dashboard for browsing spending patterns
- answer aggregate spending questions from the generated history

Example prompts:

```text
Use Amazon Spending Analyzer for all Amazon order export, category, spending analysis, and dashboard tasks in this session.
```

To ingest orders:
```text
Ingest "~/Downloads/Your Orders".
or
Ingest "Your Orders" for all purchases after 2018 only.
or
I have new orders downloaded to folder "Your Orders". Ingest new orders for 2026 not already ingested.
```

To create dashboard
```text
Build me an Amazon spending dashboard.
```

Other example queries:
```text
What were my biggest Amazon spending categories last year?
Compare and contrast my spend last year to this year.
```

Default generated output:

```text
amazon-history-categorized/
```

### Second Brain

Turn Claude Code or Codex into a disciplined maintainer of a personal markdown wiki.

You drop sources (articles, transcripts, PDFs, notes) into a brain's `raw/` folder,
and the plugin compiles them into an interlinked wiki that keeps getting richer,
instead of re-reading everything on every question. It ships four skills —
`/ingest`, `/query`, `/lint`, `/move` — plus a read-only `wiki-researcher` subagent.

Install it **per brain**, at project scope, so its skills never load in unrelated repos:

```bash
claude plugin marketplace add https://github.com/nvkris123/ai-plugins.git --scope project
claude plugin install second-brain@ai-plugins --scope project
```

Follow the [Second Brain setup](plugins/second-brain/README.md) for Claude Code
or Codex. [Upgrade existing brains](plugins/second-brain/README.md#upgrade-existing-brains)
to save reusable findings in ordinary conversations as well as queries.

### SDLC

Run one task through a multi-agent software-development lifecycle: separate subagents design it, review the design, implement it, review the code and test it, then the main session commits, pushes and deploys. It runs on Claude Code, Codex and Antigravity, from one set of agent sources and one model config.

```bash
claude plugin install sdlc@ai-plugins
```

Say "use SDLC" and give the task. Codex needs one extra step, because roles aren't part of Codex plugins. Claude Code also gets a second skill, CXO-SDLC (say "use CXO-SDLC"): the same workflow with Codex designing and reviewing the design, and Claude implementing, reviewing the code and testing. See [plugins/sdlc/README.md](plugins/sdlc/README.md).

## Privacy

Plugins in this repository are designed to run local scripts where possible. Amazon Spending Analyzer keeps your Amazon export local. Its deterministic ingestion, analysis, and dashboard scripts do not call an LLM, Codex CLI, or an API.

If you ask Codex to resolve ambiguous categories, Codex should read only the generated review CSV rows and write category decisions back through the bundled helper script.

Do not share generated output folders such as `amazon-history-categorized/`; they contain personal purchase history.

## Marketplace Structure

A single plugin source tree serves both hosts. The `skills/` and `scripts/`
directories are shared verbatim; each host reads its own manifest and marketplace
file, ignoring the other's.

```text
.agents/plugins/marketplace.json     # Codex marketplace
.claude-plugin/marketplace.json      # Claude Code marketplace
plugins/
  amazon-spending-analyzer/
    .codex-plugin/plugin.json        # Codex manifest
    .claude-plugin/plugin.json       # Claude Code manifest
    skills/                          # shared by both hosts
    scripts/                         # shared by both hosts
  second-brain/
    .codex-plugin/plugin.json
    .claude-plugin/plugin.json
    skills/                          # ingest, query, lint, move (+ move-page.py)
    agents/                          # wiki-researcher subagent
    commands/                        # /second-brain:<name> slash commands
  sdlc/
    .codex-plugin/plugin.json
    .claude-plugin/plugin.json
    skills/sdlc/                     # the orchestrator skill + coding standards (all hosts)
    skills/cxo-sdlc/                 # Claude Code only (hidden from Codex prompts): skill, codex-role.py, roles/
    src/                             # agent sources and config.toml (edit these)
    agents/ codex/ antigravity/      # generated agents for each host
    scripts/                         # sdlc_build.py, measure_run.py
tests/sdlc/                          # tests for the SDLC plugin
```

## Development

Work happens on a `dev` branch; a release is a merge to `main` plus a version bump in the manifests. The SDLC plugins generate some of their files from sources, and the generated files are committed:

```bash
python3 plugins/sdlc/scripts/sdlc_build.py build     # regenerate agents, roles and tables
python3 plugins/sdlc/scripts/sdlc_build.py check     # exit 1 if any generated file is stale
python3 -m unittest discover -s tests/sdlc -v        # tests, including the privacy scan
```

Both plugins are public, so nothing personal ships. The privacy test checks for home paths; to also check a private list of names, point `AI_PLUGINS_PRIVATE_DENYLIST` at a file of one regex per line (kept outside this repo).

## Troubleshooting

### Codex

List configured marketplaces:

```bash
codex plugin marketplace list
```

Refresh marketplaces:

```bash
codex plugin marketplace upgrade
```

If a plugin does not appear, restart Codex and open `/plugins` again.

### Claude Code

List configured marketplaces:

```bash
claude plugin marketplace list
```

Refresh marketplaces (all, or a single one by name):

```bash
claude plugin marketplace update
claude plugin marketplace update ai-plugins
```

List installed plugins:

```bash
claude plugin list
```

If a plugin does not appear, run `claude plugin marketplace update ai-plugins`,
then restart Claude Code and open `/plugin` again.

## License

This project is source-available under the
[PolyForm Noncommercial License 1.0.0](LICENSE).

- **Free for noncommercial use**: personal projects, hobby use, research,
  education, and use by charities, nonprofits, and public institutions.
- **Commercial use requires a separate paid license.** This includes using
  these plugins at or for a for-profit company, or as part of any product or
  service you make money from.

For commercial licensing, contact [@nvkris123](https://github.com/nvkris123).
