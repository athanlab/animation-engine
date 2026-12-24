# AthanLab voices (Burmese and English)

[AthanLab](https://athanlab.com) is an AI voice studio for Myanmar. Its MCP server, [`@athanlab/mcp`](https://www.npmjs.com/package/@athanlab/mcp),
gives Claude Code and Codex the `athanlab_*` tools: list voices, quote a script, speak it, download the audio.
This fork ships the config for both agents. AthanLab is optional; the engine works without it.

## 1. What you need
- Node.js 20 or later (`node --version`).
- An AthanLab account with API access: see [athanlab.com/docs](https://athanlab.com/docs#access) for the plans that include it.
- An API key from [athanlab.com/dashboard/api](https://athanlab.com/dashboard/api). Give it a low monthly character budget and an expiry date.

Creating audio spends your AthanLab characters. Quotes and voice previews are free.

## 2. Set the key
The committed configs hold no key. They read `ATHANLAB_API_KEY` from your environment. Never paste the key into a chat or commit it.
The engine's `.env` file is not read by the MCP server.

Windows (PowerShell), then open a new terminal. This prompts for the key, so it stays out of your command history:
```powershell
[Environment]::SetEnvironmentVariable('ATHANLAB_API_KEY', (Read-Host 'AthanLab API key'), 'User')
```
macOS / Linux, for the current shell:
```bash
read -rs ATHANLAB_API_KEY && export ATHANLAB_API_KEY
```

## 3. Connect the agent

**Inside this repository** there is nothing to add. Start the agent in this folder:

| Agent | Config | First run |
|---|---|---|
| Claude Code | [`.mcp.json`](../.mcp.json) | approve the `athanlab` server when asked |
| Codex CLI | [`.codex/config.toml`](../.codex/config.toml) | trust the project when asked |

Type `/mcp` in either agent to see the connection.

**In every project** (your stories live in another folder):

- Claude Code: add the `athanlab` block from [`.mcp.json`](../.mcp.json) to that project's `.mcp.json`.
- Codex CLI: copy the `[mcp_servers.athanlab]` table from [`.codex/config.toml`](../.codex/config.toml) into `~/.codex/config.toml`.

**Codex desktop app:** it does not load your shell profile, so it needs an `env` table instead of `env_vars`. Follow the
[Codex desktop section](https://www.npmjs.com/package/@athanlab/mcp#codex-desktop) of the package README.

## 4. Use it for a Short
Ask the agent:

```
Use the animation-engine skill. Make the voice for stories/<name>/script.txt with AthanLab: show me the voices and a quote first.
```

It speaks the script as one combined WAV. The engine then needs a start and an end for **every word**, and AthanLab reports times
per line, not per word. Get word times one of two ways:

- `python -m engine voice stories/<name> --audio <combined.wav>` sends the audio to ElevenLabs for transcription. It needs an ElevenLabs key.
- Supply your own `words.json`, a list like `[{"w":"Hello","s":0.0,"e":0.4}]`, next to `voice.mp3`.

## Known limit: Burmese captions
The engine's caption font (Fredoka) has no Burmese letters, so Burmese words in `words.json` do not render as burned-in captions.
Burmese **audio** is fine. For Burmese subtitles, make an SRT from the `manifest.json` that AthanLab writes and add it in your editor or on upload.

Burmese text **inside the picture** does work: a phone screen, a shop sign, a title that types itself. Ask the agent for it, or see
[Lettering and Burmese text](../engine/SCENE_API.md#lettering-and-burmese-text). Windows has a Burmese font already. If `python -m engine doctor`
finds none, install Noto Sans Myanmar, Padauk or Pyidaungsu. Write in Unicode, not Zawgyi.

## Troubleshooting
- `ATHANLAB_API_KEY is not set`: set it, then restart the agent from a new terminal.
- `402 plan_required`: the account has no API access at the moment.
- Everything else: [package README](https://www.npmjs.com/package/@athanlab/mcp#troubleshooting).
