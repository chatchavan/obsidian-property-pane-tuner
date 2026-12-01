#!/usr/bin/env python3
"""Re-capture preview-template.json from a running Obsidian.

    python3 scripts/capture_template.py --vault "<path to an open vault>"

Use a test vault. The script copies the notes in demo/ into
<vault>/_property-pane-tuner-demo/, opens the demo note in Live Preview with in-note
backlinks, saves the DOM the preview needs, then closes the tab, restores the settings it
touched (Properties visibility, the properties-layout snippet) and deletes the folder.

Needs the Obsidian CLI (Settings > General > Advanced). Standard library only.
Run it after an Obsidian update changes the Properties or backlinks markup.
"""
import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
OUT = ROOT / "preview-template.json"
FOLDER = "_property-pane-tuner-demo"
NOTE = "Property pane demo.md"
CLI_CANDIDATES = ["/Applications/Obsidian.app/Contents/MacOS/obsidian-cli", "/usr/local/bin/obsidian"]
OBSIDIAN_JSON = Path.home() / "Library/Application Support/obsidian/obsidian.json"
# Body classes that describe Obsidian itself; plugin- and window-specific ones are dropped.
KEEP_BODY = ("theme-", "mod-", "show-", "is-frameless", "obsidian-app", "is-floating-nav", "auto-full-screen")

# Runs inside the vault's window. Kept free of // comments: it is joined into one line.
JS = r"""
const P = __VAULT__; const FILE = __FILE__; const SNIP = 'properties-layout';
if (app.vault.adapter.basePath !== P) return 'ERROR: the open window is not this vault';
const wait = ms => new Promise(r => setTimeout(r, ms));
let f = null;
for (let i = 0; i < 50 && !(f = app.vault.getAbstractFileByPath(FILE)); i++) await wait(200);
if (!f) return 'ERROR: Obsidian did not pick up the demo note';
for (let i = 0; i < 50; i++) {
  const n = Object.values(app.metadataCache.resolvedLinks).filter(l => l[FILE]).length;
  if (n >= 2) break; await wait(200);
}
const propsCfg = app.vault.getConfig('propertiesInDocument');
if (propsCfg !== 'visible') app.vault.setConfig('propertiesInDocument', 'visible');
const snipOn = app.customCss.enabledSnippets.has(SNIP);
if (snipOn) app.customCss.setCssEnabledStatus(SNIP, false);
const leaf = app.workspace.getLeaf('tab');
try {
  await leaf.openFile(f, { state: { mode: 'source', source: false } });
  app.workspace.setActiveLeaf(leaf, { focus: true });
  await wait(1500);
  const v = leaf.view;
  const bl = v.containerEl.querySelector('.embedded-backlinks');
  if (bl && bl.style.display === 'none' && v.canToggleBacklinks && v.canToggleBacklinks()) v.toggleBacklinks();
  await wait(2000);
  if (activeDocument.activeElement && activeDocument.activeElement.blur) activeDocument.activeElement.blur();
  const sizer = v.containerEl.querySelector('.cm-sizer');
  if (!sizer || !sizer.querySelector('.metadata-container') || !sizer.querySelector('.embedded-backlinks .backlink-pane'))
    return 'ERROR: Properties or in-note backlinks did not render';
  const touched = [];
  sizer.querySelectorAll('input').forEach(i => {
    if (i.type === 'checkbox') { if (i.checked) { i.setAttribute('checked', ''); touched.push([i, 'checked']); } }
    else if (i.value) { i.setAttribute('value', i.value); touched.push([i, 'value']); }
  });
  const parts = {};
  for (const ch of sizer.children) {
    if (ch.classList.contains('cm-contentContainer')) {
      const cc = ch.cloneNode(true);
      cc.querySelectorAll('.cm-gutters,.cm-widgetBuffer').forEach(x => x.remove());
      parts[ch.className.split(' ')[0]] = cc.outerHTML;
    } else parts[ch.className.split(' ')[0]] = ch.outerHTML;
  }
  touched.forEach(([i, a]) => i.removeAttribute(a));
  const chain = []; let e = sizer;
  while (e && !e.classList.contains('workspace-leaf')) {
    chain.unshift({ tag: e.tagName.toLowerCase(), cls: e.className, type: e.getAttribute('data-type') });
    e = e.parentElement;
  }
  const cm = [];
  for (const s of document.styleSheets) {
    if (s.href) continue;
    let t = ''; try { t = [...s.cssRules].map(r => r.cssText).join(' '); } catch (x) { continue; }
    if (t.includes('ͼ1') || t.includes('ͼ2')) cm.push(t);
  }
  return JSON.stringify({
    obsidianVersion: require('electron').ipcRenderer.sendSync('version'),
    htmlClass: document.documentElement.className,
    htmlStyle: document.documentElement.getAttribute('style') || '',
    bodyClass: document.body.className, bodyStyle: document.body.getAttribute('style') || '',
    chain, sizerClass: sizer.className,
    sizerChildren: [...sizer.children].map(c => c.className.split(' ')[0]),
    parts, cmCss: cm.join(' ')
  });
} finally {
  leaf.detach();
  if (snipOn) app.customCss.setCssEnabledStatus(SNIP, true);
  if (propsCfg !== 'visible') app.vault.setConfig('propertiesInDocument', propsCfg);
}
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", required=True, help="path of a vault that is open in Obsidian (use a test vault)")
    args = ap.parse_args()

    vault = Path(os.path.expanduser(args.vault)).resolve()
    if not (vault / ".obsidian").is_dir():
        sys.exit(f"Not a vault: {vault}")
    reg = json.loads(OBSIDIAN_JSON.read_text()) if OBSIDIAN_JSON.exists() else {}
    if not reg.get("cli"):
        sys.exit("The Obsidian CLI is off: Settings > General > Advanced > Command line interface.")
    if not any(os.path.normpath(v["path"]) == str(vault) and v.get("open") for v in reg.get("vaults", {}).values()):
        sys.exit(f"Open the vault in Obsidian first: {vault}")
    cli = next((c for c in CLI_CANDIDATES if os.path.exists(c)), None)
    if not cli:
        sys.exit("Obsidian CLI not found.")

    target = vault / FOLDER
    if target.exists():
        sys.exit(f"{target} already exists (left over from an earlier run?). Remove it and retry.")
    shutil.copytree(DEMO, target)
    try:
        code = "".join(line.strip() + " " for line in JS.strip().splitlines())
        code = code.replace("__VAULT__", json.dumps(str(vault))).replace("__FILE__", json.dumps(f"{FOLDER}/{NOTE}"))
        r = subprocess.run([cli, f"vault={vault.name}", "eval", f"code=(async()=>{{{code}}})()"],
                           capture_output=True, text=True, timeout=90)
    finally:
        shutil.rmtree(target)
    out = (r.stdout or "").strip()
    if out.startswith("=> "):
        out = out[3:]
    if not out.startswith("{"):
        sys.exit(f"Capture failed: {out or r.stderr.strip()}")
    t = json.loads(out)
    t["bodyClass"] = " ".join(c for c in t["bodyClass"].split() if c.startswith(KEEP_BODY))
    t["source"] = f"Captured from demo/{NOTE} (Live Preview, default theme) by scripts/capture_template.py."
    text = json.dumps(t, ensure_ascii=False, indent=1) + "\n"
    tmp = OUT.with_name(f".{OUT.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, OUT)
    print(f"Wrote {OUT.relative_to(ROOT)} (Obsidian {t['obsidianVersion']}, {len(text)} bytes).")


if __name__ == "__main__":
    main()
