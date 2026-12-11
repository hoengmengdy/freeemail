import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { buildEmailDocument, EmailViewer } from "./EmailViewer";

describe("EmailViewer", () => {
  it("strips scripts, handlers and remote resources even if server missed them", () => {
    const doc = buildEmailDocument(
      '<p onclick="x()">Hi</p><script>alert(1)</script><img src="https://t.example/p.gif"><a href="javascript:alert(1)">x</a><iframe src="https://e"></iframe>',
    );
    expect(doc).not.toContain("<script>alert");
    expect(doc).not.toContain("onclick");
    expect(doc).not.toContain("javascript:");
    expect(doc).not.toContain("<iframe");
    expect(doc).toContain("default-src 'none'");
    expect(doc).toContain("<p>Hi</p>");
  });

  it("renders inside a sandbox without scripts or same-origin access", () => {
    const { container } = render(<EmailViewer html="<p>Hello</p>" title="Test" />);
    const iframe = container.querySelector("iframe")!;
    const sandbox = iframe.getAttribute("sandbox") ?? "";
    expect(sandbox).not.toContain("allow-scripts");
    expect(sandbox).not.toContain("allow-same-origin");
    expect(iframe.getAttribute("referrerpolicy")).toBe("no-referrer");
  });
});
