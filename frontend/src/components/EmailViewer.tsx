import DOMPurify from "dompurify";
import { useMemo } from "react";

/**
 * Renders already server-sanitized HTML inside a fully sandboxed iframe.
 * Defense in depth:
 *  - server: nh3 allowlist, remote images stripped (tracking pixels)
 *  - client: DOMPurify pass
 *  - iframe: sandbox without allow-scripts / allow-same-origin
 *  - CSP: no network access except data: images
 */
export function buildEmailDocument(html: string): string {
  const clean = DOMPurify.sanitize(html, {
    FORBID_TAGS: ["style", "script", "iframe", "object", "embed", "form", "input", "link", "meta", "base"],
    FORBID_ATTR: ["style", "srcset", "background"],
    ALLOW_DATA_ATTR: false,
  });
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:">
<meta name="referrer" content="no-referrer">
<base target="_blank">
<style>
  html,body{margin:0;padding:0;background:#fff;color:#18181b}
  body{padding:20px;font:14px/1.55 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;word-wrap:break-word;overflow-wrap:anywhere}
  img{max-width:100%;height:auto}
  table{max-width:100%}
  a{color:#6d28d9}
  pre{white-space:pre-wrap}
</style></head><body>${clean}</body></html>`;
}

export function EmailViewer({ html, title }: { html: string; title: string }) {
  const doc = useMemo(() => buildEmailDocument(html), [html]);
  return (
    <iframe
      title={title}
      srcDoc={doc}
      sandbox="allow-popups allow-popups-to-escape-sandbox"
      referrerPolicy="no-referrer"
      className="h-[60vh] min-h-80 w-full rounded-lg border border-border bg-white"
    />
  );
}
