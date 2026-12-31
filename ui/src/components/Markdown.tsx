import ReactMarkdown from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import { Mermaid } from "./Mermaid";

// Renders Markdown from templates and the AI. react-markdown never renders raw HTML, which matters
// because messages quote what other people wrote.
export function Markdown({ text, className = "" }: { text: string; className?: string }) {
  return (
    <div className={`md ${className}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]}
        components={{
          a: ({ href, children }) => <a href={href} target={href?.startsWith("#") ? undefined : "_blank"} rel="noreferrer">{children}</a>,
          // ```mermaid blocks in the docs become diagrams (outside <pre>, which would change the font);
          // other code stays code.
          pre: ({ node, children }) => {
            const first = node?.children?.[0] as { properties?: { className?: string[] } } | undefined;
            return first?.properties?.className?.includes("language-mermaid") ? <>{children}</> : <pre>{children}</pre>;
          },
          code: ({ className, children }) => className === "language-mermaid"
            ? <Mermaid code={String(children).trim()} />
            : <code className={className}>{children}</code>,
        }}>
        {text}
      </ReactMarkdown>
    </div>
  );
}
