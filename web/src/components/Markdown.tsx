import { Check, Copy } from "lucide-react";
import { memo, useState } from "react";
import type { ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";

function textOf(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (node && typeof node === "object" && "props" in node) return textOf((node as { props: { children?: ReactNode } }).props.children);
  return "";
}

function Pre({ children }: { children?: ReactNode }) {
  const [copied, setCopied] = useState(false);
  return (
    <pre>
      <button className="btn sm ghost icon copy" onClick={() => {
        navigator.clipboard.writeText(textOf(children)).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); });
      }}>
        {copied ? <Check size={14} /> : <Copy size={14} />}
      </button>
      {children}
    </pre>
  );
}

const cells = (line: string) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").length;

/** Small models often emit a table delimiter row with the wrong number of
 * columns (e.g. "| :--- | :--- :--- |"), which breaks GFM tables. Rebuild it. */
export function repairTables(text: string): string {
  const lines = text.split("\n");
  for (let i = 1; i < lines.length; i++) {
    const header = lines[i - 1];
    const line = lines[i];
    if (/^\s*\|.*\|\s*$/.test(header) && /^\s*\|?[\s:|-]+\|?\s*$/.test(line) && line.includes("-")) {
      const n = cells(header);
      if (cells(line) !== n) lines[i] = `|${" --- |".repeat(n)}`;
    }
  }
  return lines.join("\n");
}

/** Images, videos and audio created by Kanga play inline. Remote images are shown
 * as links instead: loading them would tell a third party what you are reading. */
function Media({ src, alt }: { src?: string; alt?: string }) {
  if (!src) return null;
  const local = src.startsWith("/api/") || src.startsWith("data:image/") || src.startsWith("blob:");
  if (!local) return <a href={src} target="_blank" rel="noreferrer noopener">{alt || src}</a>;
  if (/\.(mp4|webm)(\?|$)/i.test(src)) return <video src={src} controls preload="metadata" poster={src.replace(/video\.mp4$/, "thumb.jpg")} />;
  if (/\.(wav|mp3|ogg|m4a)(\?|$)/i.test(src)) return <audio src={src} controls preload="metadata" />;
  return <img src={src} alt={alt || ""} loading="lazy" />;
}

export const Markdown = memo(function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[[rehypeHighlight, { detect: true, ignoreMissing: true }]]}
        components={{ pre: Pre, img: Media, a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer noopener">{children}</a> }}>
        {repairTables(text)}
      </ReactMarkdown>
    </div>
  );
});
