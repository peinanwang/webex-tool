// Exports every ```mermaid block in docs/diagrams.md and docs/USE_CASES.md as PNG + SVG pictures in
// docs/images/diagrams/, for slides and reports. The Markdown stays the source: edit it, then run
//   node ui/scripts/export-diagrams.cjs        (from the repo root; needs `npm install` in ui/ once)
// It draws the diagrams in a headless browser with the same mermaid library the app uses.
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const root = path.resolve(__dirname, "..", "..");
const out = path.join(root, "docs", "images", "diagrams");
const sources = [
  ["diagrams.md", ["1-big-picture", "2-what-goes-to-the-ai", "3-incoming-message", "4-chat-question", "5-a-day", "6-code-map"]],
  ["USE_CASES.md", ["use-case-map"]],
];
const FONT = "ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif";

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ deviceScaleFactor: 2, viewport: { width: 1600, height: 1200 } });
  await page.setContent(`<html><body style="margin:0;background:white;font-family:${FONT}"><div id="d"></div></body></html>`);
  await page.addScriptTag({ path: path.join(root, "ui", "node_modules", "mermaid", "dist", "mermaid.min.js") });
  await page.evaluate((font) => window.mermaid.initialize({ startOnLoad: false, securityLevel: "strict", fontFamily: font }), FONT);
  for (const [file, names] of sources) {
    const text = fs.readFileSync(path.join(root, "docs", file), "utf8");
    const blocks = [...text.matchAll(/```mermaid\n([\s\S]*?)```/g)].map((m) => m[1]);
    if (blocks.length !== names.length) throw new Error(`${file}: ${blocks.length} diagrams, expected ${names.length}; update the names list`);
    for (let i = 0; i < blocks.length; i++) {
      const svg = await page.evaluate(async ([code, id]) => {
        const { svg } = await window.mermaid.render(id, code);
        document.getElementById("d").innerHTML = svg;
        return svg;
      }, [blocks[i], `m${i}`]);
      fs.writeFileSync(path.join(out, `${names[i]}.svg`), svg);
      await page.locator("#d svg").screenshot({ path: path.join(out, `${names[i]}.png`) });
      console.log(`docs/images/diagrams/${names[i]}.png + .svg`);
    }
  }
  await browser.close();
})();
