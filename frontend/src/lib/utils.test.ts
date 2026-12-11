import { describe, expect, it } from "vitest";
import { countdown, csvCell, formatBytes, initials, timeAgo } from "./utils";

describe("utils", () => {
  const now = new Date("2026-12-03T10:00:00Z").getTime();

  it("formats countdowns and expiry", () => {
    expect(countdown("2026-12-03T10:09:05Z", now)).toBe("09:05");
    expect(countdown("2026-12-03T11:00:01Z", now)).toBe("1:00:01");
    expect(countdown("2026-12-03T09:59:59Z", now)).toBeNull();
  });

  it("formats relative time", () => {
    expect(timeAgo("2026-12-03T09:59:58Z", now)).toBe("just now");
    expect(timeAgo("2026-12-03T09:58:00Z", now)).toBe("2m ago");
    expect(timeAgo("2026-12-03T07:00:00Z", now)).toBe("3h ago");
  });

  it("neutralises CSV formula injection and escapes quotes", () => {
    expect(csvCell("=HYPERLINK(1)")).toBe("'=HYPERLINK(1)");
    expect(csvCell('a "b", c')).toBe('"a ""b"", c"');
    expect(csvCell(null)).toBe("");
  });

  it("formats bytes and initials", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(initials("Bob Sender")).toBe("BS");
    expect(initials("alice@x.dev")).toBe("AL");
  });
});
