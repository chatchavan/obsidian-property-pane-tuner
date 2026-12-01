# CLAUDE.md

Local web app that generates and applies `properties-layout.css` (Properties box, position,
backlinks panel) to Obsidian vaults, with light/dark previews. User-facing docs: `README.md`.
Design history and CSS gotchas: `docs-dev/properties-layout.md`.

## Layout

- `server.py`: stdlib `ThreadingHTTPServer` on 127.0.0.1:8791 (random port fallback). Vault
  list, vault state, apply/enable/remove, `app.css` from the Obsidian asar, the vault's other
  snippets for the preview. No dependencies.
- `index.html`: the whole UI. `buildCss(settings)` generates the snippet; `DEFAULTS` holds
  every setting (backlinks defaults equal Obsidian's own values). Previews are `srcdoc`
  iframes (`frameHtml`, `updatePreview`).
- `preview-template.json`: captured DOM; regenerate with `scripts/capture_template.py`
  from `demo/`, never edit by hand.
- Personal, git-ignored: `config.json` (seed vault list), `state.json` (remembered list,
  written by the app), `backups/`, `Ω start property pane tuner.command` (copy of the
  tracked `.command.example`; the user wants the real launcher untracked).

## Conventions

- Keep the snippet name `properties-layout` and the header `/* properties-css-tuner
  settings: {json} */`: existing snippets in the user's vaults are found and reloaded by them.
- New settings: add to `DEFAULTS`, a control whose `id` (or radio `name`) equals the key,
  `UNITS` for ranges, and handle old snippets that lack the key (they merge with `DEFAULTS`;
  renamed keys need a mapping in `loadState`, see `blHideToolbar`).
- Settings text goes into a CSS comment and CSS strings: escape `*/` in the header and use
  `cssString()` for `content:`.
- No personal paths or names in tracked files; this repo is public.

## Testing

- Use a test vault, never the user's main vault (which ones: `CLAUDE.local.md`, untracked). Drive
  Obsidian with `obsidian vault="<name>" eval code="…"` (`vault=` before `eval`).
- Before applying anything to a vault for a test, copy its `properties-layout.css`: the user
  tunes their vaults with this app, and Apply overwrites their settings. Restore it after.
  Keep **Auto-apply** unchecked in the page while testing.
- The test vault's window is often behind the user's main vault: Reading view does not render
  and `dev:screenshot` is stale. `require('@electron/remote').getCurrentWindow().show()` in
  `eval` fixes that. Live Preview measurements work regardless.
- Check the preview by measuring inside the iframe (`contentDocument`) and against the real
  app at the same pane width; hover can only be tested with a real pointer.
- POST endpoints need `-H 'X-Tuner: 1'` with curl.
