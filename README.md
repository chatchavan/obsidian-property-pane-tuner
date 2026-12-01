# Obsidian property pane tuner

A small local web app that restyles Obsidian's **Properties** area and the **in-note
backlinks** panel with a CSS snippet, and applies it to any of your vaults:

- Properties in a rounded box with its own background, compact rows, optional heading and
  "Add property" button;
- Properties at the top or **at the bottom of the note**, stacked with or **side by side
  with the backlinks panel**;
- backlinks panel: rename or hide "Linked mentions" / "Unlinked mentions", text sizes,
  counts, flat excerpts, a max height, and the toolbar icons shown, collapsed into a "…"
  button, or hidden, at any of 9 positions;
- hide Properties per note, in Live Preview and Reading view, through a CSS class in
  `cssclasses` (default `hide-properties`) or a ticked checkbox property;
- live **light and dark previews** rendered with Obsidian's own stylesheet, before anything
  is written.

Everything is CSS: no Obsidian plugin is installed. Layout changes affect Live Preview only; hiding per note also works in Reading view.

## Requirements

- macOS (the app reads Obsidian's files from their macOS locations).
- Obsidian 1.12 or later (developed against 1.15.1).
- Python 3.9+ (standard library only, no packages to install).
- Optional: Obsidian's command line interface (Settings → General → Advanced → *Command
  line interface*). With it, the app can switch the snippet on in a vault that is open.

## Setup

```bash
git clone https://github.com/chatchavan/obsidian-property-pane-tuner.git
cd obsidian-property-pane-tuner
cp config.example.json config.json        # list the vaults you want in the drop-down
```

Optionally make a double-clickable launcher:

```bash
cp "Ω start property pane tuner.command.example" "Ω start property pane tuner.command"
chmod +x "Ω start property pane tuner.command"
```

`config.json`, `state.json` and the `.command` are git-ignored.

## Run

```bash
python3 server.py --open
```

or double-click the launcher. The page is at `http://localhost:8791/` (a random port if 8791
is taken; starting it twice just reopens the running one). Stop it with **Stop server** or
Ctrl+C.

## Use

1. **Pick a vault.** The drop-down starts with the vaults in `config.json`. **Add** a path,
   **Import from Obsidian…** to pick from the vaults Obsidian knows, or **Remove from list**
   (only the list entry goes; the vault is not touched). The list is kept in `state.json`.
2. **Tune.** Watch the light and dark previews. Set the preview's pane width to see when the
   two panels stack.
3. **Apply to vault**, or turn on **Auto-apply while tuning**: an open vault updates within
   a second, because Obsidian reloads an enabled snippet when its file changes.
4. **Copy these settings to** another vault in the list, e.g. after tuning in a test vault:
   the current settings become that vault's snippet and are switched on; its previous
   snippet is saved in `backups/`.
5. **Remove snippet** switches it off and deletes the file.

The snippet is `<vault>/.obsidian/snippets/properties-layout.css`. Its first line stores the
settings, so choosing a vault loads what is applied there.

How the snippet is switched on the first time:
- vault open and the Obsidian CLI on: through the CLI, after checking the window really is
  that vault;
- vault closed: added to the vault's `appearance.json` (a backup goes to `backups/`);
- vault open, CLI off: switch on "properties-layout" once in Settings → Appearance → CSS
  snippets.

"Side by side" needs the backlinks panel in the note: Settings → Core plugins → Backlinks →
*Show backlinks at the bottom of notes*. The page warns when it is off.

## Preview

Each preview is an iframe with Obsidian's `app.css`, read from the installed app (the newest
`~/Library/Application Support/obsidian/obsidian-<version>.asar`, else the copy in
`/Applications/Obsidian.app`), the DOM of a demo note captured from Obsidian
(`preview-template.json`), the vault's other enabled snippets (optional) and the generated
CSS. Only Obsidian's default theme is shown. At the same pane width the preview matched the
real app to within 4 px.

When an Obsidian update changes the Properties or backlinks markup, re-capture the template
from a **test vault** that is open in Obsidian (the CLI must be on):

```bash
python3 scripts/capture_template.py --vault "/path/to/Test Vault"
```

It copies `demo/` into `_property-pane-tuner-demo/` in that vault, captures the DOM,
restores what it changed and deletes the folder.

## How the CSS works

In Live Preview, `.cm-sizer` is a flex column holding the inline title, `.metadata-container`
(Properties), the note text and `.embedded-backlinks`. The snippet makes it a wrapping flex
row; Properties and backlinks share the last row (or stack below a pane width, through a
container query). Properties sizes use Obsidian's own `--metadata-*` variables. Custom
heading text hides the original text (`font-size: 0`) and draws the new one with `::after`.
More detail and the gotchas found on the way: [`docs-dev/properties-layout.md`](docs-dev/properties-layout.md).

## Limits

- Relies on Obsidian's internal class names; an update may need re-tuning or a re-capture.
- With Properties at the bottom, editing them means scrolling to the end of the note.
- Reading view keeps Properties at the top: it renders only the sections near the screen, so
  on long notes the header (Properties) and footer (backlinks) are never in the page at the
  same time, and CSS cannot move one next to the other. Hiding per note works there.
- Source mode is not changed; the default theme is assumed.
- The "…" toolbar opens on hover (CSS only), not on click.

## Security

The server listens on 127.0.0.1 only, rejects requests whose `Host` is not localhost, and
requires an `X-Tuner: 1` header on every POST, which other web pages cannot send without a
CORS preflight that is never answered. It writes only the snippet file and `appearance.json`
inside folders that contain `.obsidian/`, plus its own `state.json`.

## License

MIT, see [LICENSE](LICENSE).
