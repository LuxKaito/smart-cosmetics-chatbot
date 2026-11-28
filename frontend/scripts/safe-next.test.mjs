// Check of the return-URL filter (src/lib/safe-next.ts). Run with `npm test`.
// For every input it also asks the URL parser where a browser would really go: the result must stay on this origin.
import assert from "node:assert/strict";
import { test } from "node:test";
import { safeNext } from "../src/lib/safe-next.ts";

const ORIGIN = "http://localhost:3000";

const accepted = [
  ["/chat", "/chat"],
  ["/appointments", "/appointments"],
  ["/appointments/LB-20261015-001", "/appointments/LB-20261015-001"],
  ["/chat?thread=abc_123&prefill=%C4%91%E1%BB%95i%20l%E1%BB%8Bch", "/chat?thread=abc_123&prefill=%C4%91%E1%BB%95i%20l%E1%BB%8Bch"],
  ["/chat#top", "/chat#top"],
  ["/", "/"],
  ["/a/../appointments", "/appointments"],
];

const rejected = [
  undefined, null, "",
  "chat", "appointments/1", "?next=/chat", "#x",
  "https://evil.com", "http://evil.com/chat", "javascript:alert(1)", "data:text/html,x", "mailto:a@b.c",
  "//evil.com", "//evil.com/chat", "///evil.com", "/.//evil.com", "/..//evil.com", "/a/..//evil.com",
  "/\\evil.com", "/\\/evil.com", "\\\\evil.com", "\\/evil.com", "/chat\\..\\x",
  "/\t/evil.com", "/\n/evil.com", "/\r/evil.com", "\t//evil.com", "/chat\u0000", "/\u007f/evil.com",
  " /chat", " //evil.com",
  "/%5Cevil.com", "/%5c/evil.com", "/%2F%2Fevil.com", "/%09/evil.com", "/%0A/evil.com", "/%0d%0aSet-Cookie:x",
  "/%255Cevil.com", "/%25252Fevil.com/..%5C", "/%2f%2fevil.com",
  "/%E0%A4%A", "/%",
];

test("paths of this site are kept (normalised)", () => {
  for (const [input, expected] of accepted) assert.equal(safeNext(input), expected, JSON.stringify(input));
});

test("everything else falls back to /chat", () => {
  for (const input of rejected) assert.equal(safeNext(input), "/chat", JSON.stringify(input));
});

test("whatever comes out always resolves to this origin", () => {
  const inputs = [...accepted.map(([input]) => input), ...rejected];
  for (const input of inputs) {
    const out = safeNext(input);
    assert.ok(out.startsWith("/") && !out.startsWith("//"), JSON.stringify(input));
    assert.equal(new URL(out, ORIGIN).origin, ORIGIN, JSON.stringify(input));
  }
});
