// The page's marked and DOMPurify, including the hooks and options installed by markdown.js.
// Node has no HTML parser. Give the sanitizer just the one anchor emitted for each test link.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const vendor = createRequire(new URL("../../modules/web/vendor/", import.meta.url));
class Anchor {
  tagName = "A";
  localName = "a";
  namespaceURI = "http://www.w3.org/1999/xhtml";
  attrs = new Map();
  get nodeName() { return this.tagName; }
  get nodeType() { return 1; }
  get attributes() { return [...this.attrs].map(([name, value]) => ({ name, value })); }
  get dataset() { return { fileHref: this.getAttribute("data-file-href") }; }
  getAttribute(k) { return this.attrs.get(k) ?? null; }
  setAttribute(k, v) { this.attrs.set(k, v); }
  removeAttribute(k) { this.attrs.delete(k); }
  removeAttributeNode(attr) { this.removeAttribute(attr.name); }
  hasChildNodes() { return false; }
}
let anchor, flush, request, answer;
const document = {
  nodeType: 9, implementation: { createHTMLDocument() {} },
  createNodeIterator(node) { const nodes = [node]; return { nextNode: () => nodes.pop() }; },
  createElement: tag => ({ nodeType: 1, localName: tag, tagName: tag.toUpperCase(), dataset: {},
    addEventListener() {}, querySelectorAll: () => [], replaceWith(node) { this.result = node; },
    append(...nodes) { this.childNodes = nodes; this.firstChild = nodes[0]; } }),
  createTextNode: text => text, getElementById() {}, addEventListener() {}, querySelectorAll: () => [],
};
const purify = vendor("./purify.min.js")({ document, Node: Anchor, Element: Anchor, NodeFilter: {} });
Object.assign(globalThis, {
  document, window: {}, location: { protocol: "http:", hostname: "localhost" }, addEventListener() {},
  marked: vendor("./marked.min.js"), BroadcastChannel: undefined, setTimeout(fn) { flush = fn; return 1; },
  DOMPurify: { addHook: purify.addHook, sanitize(html, options) {
    const [, attrs, label] = html.match(/<a ([^>]+)>([^<]*)<\/a>/);
    anchor = new Anchor();
    for (const [, k, v] of attrs.matchAll(/([\w-]+)="([^"]*)"/g)) anchor.setAttribute(k, v);
    purify.sanitize(anchor, { ...options, IN_PLACE: true });
    anchor.childNodes = [{ nodeType: 3, nodeValue: label, replaceWith() {} }];
    anchor.textContent = label;
    return "";
  } },
  fetch: async (url, opts) => {
    if (url === "/i18n.json") return Response.json({ lang: "en", messages: {}, fallback: {} });
    request = [url, opts.method, opts.headers["X-Hub"], JSON.parse(opts.body).items];
    return Response.json({ items: [answer] });
  },
});
const { md, linkAll, linkFileUrls } = await import("../../modules/web/static/js/markdown.js");
function link(source) {
  anchor = null;
  const root = md(source);
  assert.ok(anchor, source);
  root.firstChild = anchor;
  root.textContent = anchor.textContent;
  root.querySelectorAll = sel => sel.includes("a[href]") && (anchor.attrs.has("href") || anchor.dataset.fileHref) ? [anchor] : [];
  anchor.replaceWith = ref => { root.firstChild = ref; };
  return linkAll(root, "D:/work", [], "writer").firstChild;
}

test("a drive link becomes a Files link only after confirmation, keeping its label and line", async () => {
  const plain = link("[Open plan](D:/Reports/Plan.md)");
  assert.equal(anchor.getAttribute("href"), null);
  assert.equal(plain.className, "path-wait");
  const line = link("[plan.md](D:/Reports/Plan.md#L12)");
  assert.equal(line.className, "path-wait");
  document.querySelectorAll = () => [plain, line];
  answer = { open: "#/reports/Plan.md" };
  await flush();
  // A file name in the label must not start a second lookup in the session folder.
  assert.deepEqual(request, ["/api/paths", "POST", "1", [{ path: "D:/Reports/Plan.md", cwd: "D:/work", hint: "" }]]);
  assert.equal(plain.result.href, "http://localhost:8788/#/reports/Plan.md?session=writer&theme=system");
  assert.equal(plain.result.firstChild.nodeValue, "Open plan");
  assert.equal(line.result.href, "http://localhost:8788/#/reports/Plan.md?line=12&session=writer&theme=system");
  assert.equal(line.result.firstChild.nodeValue, "plan.md");
  assert.equal(line.result.target, "_blank");
  assert.equal(line.result.rel, "noopener");
});

test("a missing or inaccessible file leaves its label", async () => {
  const pending = link("[missing](D:/Reports/missing.md#L8)");
  assert.equal(pending.className, "path-wait");
  document.querySelectorAll = () => [pending];
  answer = {};
  await flush();
  assert.equal(pending.result.nodeValue, "missing");
});

test("decode once, distinguish an escaped # from the line, keep Unix paths", () => {
  for (const [target, path, line] of [
    ["d:\\docs\\plan.md#L12", "d:/docs/plan.md", "12"],
    ["<D:\\my docs\\plan 1.md>", "D:/my docs/plan 1.md", ""],
    ["D:/docs/%CE%B1%26b.md:45:3", "D:/docs/α&b.md", "45"],
    ["file:///D:/my%20docs/a%23%2520.md#L7", "D:/my docs/a#%20.md", "7"],
    ["file:///tmp/my%20docs/m%26n.png:9", "/tmp/my docs/m&n.png", "9"],
    ["/home/x/docs/plan.md:42:2", "/home/x/docs/plan.md", "42"],
  ]) {
    const node = link("[read](" + target + ")");
    assert.equal(node.dataset.orig, path, target);
    assert.equal(node.dataset.line, line, target);
  }
});

test("a file URL in backticks uses the same drive path and keeps its label", () => {
  const code = { textContent: "file:///C:/my%20docs/plan.md#L12", closest: () => null, replaceWith(node) { this.link = node; } };
  globalThis.NodeFilter = { SHOW_TEXT: 4 };
  document.createTreeWalker = () => ({ nextNode: () => false });
  linkFileUrls({ textContent: code.textContent, querySelectorAll: () => [code] });
  assert.equal(code.link?.dataset.orig, "C:/my docs/plan.md");
  assert.equal(code.link.dataset.line, "12");
  assert.equal(code.link.firstChild, code);
});

test("ordinary links keep their href, malformed paths and forged attributes trigger no Files lookup", () => {
  for (const href of ["https://example.org/a#L12", "http://example.org/b", "docs/plan.md", "/api/info"]) {
    assert.equal(link("[url](" + href + ")").getAttribute("href"), href);
  }
  for (const href of ["D:relative.md", "d://host/file", "file://host/d:/file", "file:////host/share", "D:%5c%5chost/path",
    "D:/%5Chost/share", "D:/%2Fhost/share", "D:/x.md?query",
    "D:/x.md#other", "D:/bad%0Aname", "D:/bad%ZZ", "javascript:alert(1)", "data:text/html,test", "other:/plan.md"]) {
    const node = link("[bad](" + href + ")");
    assert.equal(node, anchor, href);
    assert.equal(node.getAttribute("href"), null, href);
  }
  const forged = link('<a data-file-href="D:/fake.md" onclick="bad()">bad</a>');
  assert.equal(forged, anchor);
  assert.equal(forged.getAttribute("data-file-href"), null);
  assert.equal(forged.getAttribute("onclick"), null);
});
