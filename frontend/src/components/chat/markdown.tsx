import ReactMarkdown, { type Components } from "react-markdown";

const components: Components = {
  p: ({ children }) => <p className="my-4 whitespace-pre-line first:mt-0 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="my-2 list-disc space-y-1 pl-5 marker:text-primary">{children}</ul>,
  ol: ({ children }) => <ol className="my-2 list-decimal space-y-1 pl-5 marker:text-primary">{children}</ol>,
  li: ({ children }) => <li className="pl-0.5">{children}</li>,
  strong: ({ children }) => <strong className="font-semibold text-foreground">{children}</strong>,
  // Chữ nghiêng làm dấu tiếng Việt khó đọc: hiển thị như chữ thường.
  em: ({ children }) => <span>{children}</span>,
  h1: ({ children }) => <h3 className="my-2 font-serif text-lg font-semibold">{children}</h3>,
  h2: ({ children }) => <h3 className="my-2 font-serif text-lg font-semibold">{children}</h3>,
  h3: ({ children }) => <h4 className="my-2 font-serif text-base font-semibold text-deep">{children}</h4>,
  // Link nội bộ (/skin, /appointments…) mở ngay trong tab; link ra ngoài mở tab mới.
  a: ({ href, children }) => {
    const internal = typeof href === "string" && href.startsWith("/") && !href.startsWith("//");
    return (
      <a
        href={href}
        {...(internal ? {} : { target: "_blank", rel: "noreferrer noopener" })}
        className="font-medium text-primary underline underline-offset-2"
      >
        {children}
      </a>
    );
  },
  code: ({ children }) => (
    <code className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]">{children}</code>
  ),
  blockquote: ({ children }) => (
    <blockquote className="my-2 border-l-2 border-primary/40 pl-3 text-muted-foreground">
      {children}
    </blockquote>
  ),
};

export function Markdown({ children }: { children: string }) {
  return <ReactMarkdown components={components}>{children}</ReactMarkdown>;
}
