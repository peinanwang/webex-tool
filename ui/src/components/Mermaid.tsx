import { useEffect, useId, useState } from "react";

// Draws a ```mermaid code block from the docs as a diagram (docs/diagrams.md, docs/USE_CASES.md).
// The mermaid library is big, so it's loaded only when a page has a diagram. It's bundled with the
// app, so it works offline. securityLevel "strict" keeps diagram text from running scripts.
// Mermaid sizes the boxes by measuring the text, so the diagram must be drawn in the same font it measured.
const FONT = "ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif";

export function Mermaid({ code }: { code: string }) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const [svg, setSvg] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let cancelled = false;
    import("mermaid").then(async ({ default: mermaid }) => {
      mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "default", fontFamily: FONT });
      try {
        const out = await mermaid.render(`mermaid-${id}`, code);
        if (!cancelled) setSvg(out.svg);
      } catch (e) {
        if (!cancelled) setError((e as Error).message);
      }
    });
    return () => { cancelled = true; };
  }, [code, id]);
  if (error) return <pre className="text-xs text-red-700">{error}</pre>;
  return <div className="mermaid-diagram my-3 overflow-x-auto" style={{ fontFamily: FONT }} dangerouslySetInnerHTML={{ __html: svg }} />;
}
