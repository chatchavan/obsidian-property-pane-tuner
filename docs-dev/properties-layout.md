# Properties layout: CSS snippet + tuner app

Status: built 2026-12-01 in `properties-css-tuner/` (see its README for usage and gotchas).
Tested in a test vault only.

## Decisions (from the user)

- CSS now, plugin later (only if CSS limits bother in daily use).
- Toggles: position top/bottom; at the bottom, beside backlinks or stacked.
- Compact: tighter rows, hide the "Properties" heading, hide "Add property".
- Scope: Live Preview only (desktop and mobile alike unless a toggle says otherwise).

## Research findings

- No community plugin moves Properties to the bottom (searched `community-plugins.json`,
  2026-12-01). Closest: Pretty Properties, Metadata Hider, Compact Empty Properties.
- Ideaverse Lite's Properties look comes from the Prism theme (`theme.css` ~line 3668):
  heading bar with `--background-secondary`, bordered content, `--metadata-gap` tightened.
  The user's main vault uses the default theme, so nothing conflicts.
- Live Preview DOM (Obsidian, verified in a test vault):
  `.cm-sizer` (flex column) > `.inline-title`, `.metadata-container`,
  `.cm-contentContainer`, `.embedded-backlinks`. All siblings, so CSS can reorder them.
- Prototype (since replaced by the generated snippet): switching
  `.cm-sizer` to `flex-direction: row; flex-wrap: wrap`, every child `flex: 0 0 100%`,
  then `order` + `flex: 1 1 0` on the two panels put Properties after the note body and
  side by side with backlinks (measured: same y, x 308 vs 563).
- Reading view uses `.mod-header` / `.mod-footer` wrappers inside a lazily rendered
  sizer; out of scope.
- Settings to know: "beside backlinks" needs `backlinkInDocument: true`, and Properties must
  not be hidden (`propertiesInDocument`); the vaults at hand had different values for both.

## Proposed solution

### Snippet

One generated file per vault: `.obsidian/snippets/properties-layout.css`, scoped to
`.markdown-source-view.mod-cm6.is-live-preview`. Its header comment holds the settings
as JSON, so the app can read back what is applied in any vault.

Settings (each a control in the app):

| Group    | Setting                                                         |
|----------|-----------------------------------------------------------------|
| Box      | background (theme grey / custom light+dark colours / none), corner radius, padding, border; same box for backlinks |
| Position | top / bottom; at the bottom: beside backlinks / stacked; space below the note text; gap between panels; width of the Properties column (%); pane width below which it stacks |
| Compact  | row height, gap between rows, font size, hide heading, hide "Add property", hide type icons |
| Devices  | desktop only / also mobile                                      |

At the bottom, a panel fills the full width when the other one is empty or hidden
(`:has()`), and both stack under the chosen pane width (container query on the view).

### Tuner app

- Folder `properties-css-tuner/` at the workspace root; Python standard-library server
  (no dependencies) serving one HTML page, which generates the CSS; double-click
  `Ω start properties CSS tuner.command`.
- Vault picker (first version): the user's vaults first, then every vault registered in
  `~/Library/Application Support/obsidian/obsidian.json`, plus a free path field
  (checked for a `.obsidian` folder).
- Controls update a CSS preview; "Apply" (or "Auto-apply") writes the snippet atomically.
  Obsidian reloads an enabled snippet when its file changes, so the result appears in
  the open vault within a second.
- Enabling the snippet the first time: if the vault is open and the Obsidian CLI is on,
  call `obsidian vault=<name> eval` with `app.customCss.setCssEnabledStatus(...)`;
  otherwise add it to `appearance.json` (backup first) while Obsidian is closed, or tell
  the user to switch it on in Settings → Appearance.
- Shows warnings: in-note backlinks off (needed for "beside"), Properties hidden in the
  vault, snippet not enabled.
- "Remove" disables the snippet and deletes the file.

### Limits

- Depends on Obsidian's internal class names; an Obsidian update can break the layout
  (the app makes re-tuning quick, not automatic).
- With Properties at the bottom, editing them means scrolling to the end of long notes.
  A later plugin could move them to the top while focused.
- Arrow-up from the first line no longer enters the Properties box.

## Preview (added 2026-12-01)

Light and dark previews in the page, built from Obsidian's real `app.css` (read from the
asar: 8-byte prefix with the header size, a pickled JSON index, file offsets counted from
the end of the header) plus a DOM captured from the demo note. Chosen over a hand-made mock
because the snippet targets Obsidian's internal classes; with the real stylesheet the
preview matched the app to within 4 px.

Capture recipe (test vault open, CLI on; now automated in `scripts/capture_template.py`): open the demo note in Live Preview,
turn on in-note backlinks for that view (`view.toggleBacklinks()`), copy each `<input>`'s
value into a `value` attribute (`checked` for checkboxes), then save the `.cm-sizer`
children's `outerHTML`, the ancestor chain from `.workspace-leaf-content`, `body`/`html`
classes and styles, and the inline stylesheets containing CodeMirror's `ͼ1`/`ͼ2` rules into
`properties-css-tuner/preview-template.json`.

The preview caught a generator bug: with custom colours and "Desktop only", the theme rule
was `body.theme-light body:not(.is-mobile) …`, which never matches; now
`body.theme-light:not(.is-mobile) …`.

## Backlinks panel controls (added 2026-12-01)

The user asked for CSS controls for the in-note backlinks panel, and for showing, hiding or
renaming "Linked mentions" and "Unlinked mentions". Renaming is CSS-only (`font-size: 0` on
`.tree-item-inner`, text in `::after`), so no plugin is needed. Hiding "Unlinked mentions"
removes its heading and results; hiding "Linked mentions" removes only the heading and keeps
the results open. Verified in the preview and in a test vault (Obsidian 1.15.1).

Toolbar (added 2026-12-01): show / collapse to "…" / hide, at one of 9 anchor points. The
collapse is CSS-only (`:hover` on the icon row, `::before` draws the "…"), so it opens on
hover, not on click; on touch devices a tap usually triggers `:hover`, untested. Snippets
saved before this change carry `blHideToolbar`; the page maps `true` to "hide".
