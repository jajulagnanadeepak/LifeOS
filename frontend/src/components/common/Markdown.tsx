import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "@/lib/utils";

/** Renders Markdown safely: raw HTML is not rendered and links open in a new tab without referrer. */
export function Markdown({ children, className }: { children: string; className?: string }) {
  return (
    <div className={cn("prose-lifeos", className)}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={{
          a: ({ href, children: c }) => {
            const safe = href && /^(https?:|mailto:|\/)/i.test(href) ? href : undefined;
            return (
              <a href={safe} target={safe?.startsWith("/") ? undefined : "_blank"} rel="noopener noreferrer nofollow">
                {c}
              </a>
            );
          },
          img: () => null,
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
