"""caneta.js in Node with a stand-in page (skipped where Node is not installed)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import caneta

STATIC = Path(caneta.__file__).parent / "web" / "static"
PAGE = """
const handlers = {};
const on = (name, fn) => (handlers[name] = handlers[name] || []).push(fn);
const elements = {};
const element = (id) => (elements[id] = { id, dataset: {}, hidden: false, textContent: "" });
const editor = element("editor");
let options, text = "", changed;
globalThis.EasyMDE = function (o) { options = o; this.codemirror = { on: (_, fn) => { changed = fn; } }; this.value = () => text; };
globalThis.window = { addEventListener: on };
globalThis.document = {
  addEventListener: on, getElementById: (id) => elements[id] || null, querySelector: () => null, querySelectorAll: () => [],
  createElement: () => ({ dataset: {} }),
  body: { dataset: { requestFailed: "falhou {status}", serverGone: "sem resposta", saveFailed: "não salvo" },
          addEventListener: on, appendChild: (e) => { elements[e.id] = e; } },
};
const fire = (name, detail) => (handlers[name] || []).forEach((fn) => fn({ detail, preventDefault() {} }));
const type = (t) => { text = t; changed(); };
"""


def run(script: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node não instalado")
    code = PAGE + (STATIC / "caneta.js").read_text(encoding="utf-8") + "\nwindow.caneta.initEditor();\n" + script
    out = subprocess.run([node, "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_preview_is_sanitized():
    result = run("""
const without = options.renderingConfig.sanitizerFunction("<b>x</b>");
globalThis.DOMPurify = { sanitize: (html, config) => ({ html, config }) };
const { html, config } = options.renderingConfig.sanitizerFunction("<b>x</b>");
console.log(JSON.stringify({ without, html, config }));""")
    assert result["without"] == ""  # library missing: show nothing rather than unfiltered HTML
    assert result["html"] == "<b>x</b>" and result["config"]["ALLOW_DATA_ATTR"] is False
    assert {"form", "style"} <= set(result["config"]["FORBID_TAGS"])


def test_workspace_loads_the_sanitizer_before_the_editor():
    page = (STATIC.parent / "templates" / "workspace.html").read_text(encoding="utf-8")
    assert 0 < page.index("vendor/purify.min.js") < page.index("vendor/easymde.min.js")
    assert "DOMPurify" in (STATIC / "vendor" / "purify.min.js").read_text(encoding="utf-8")[:200]


def test_failed_save_warns_and_stays_until_saved():
    result = run("""
const status = element("save-status"), seen = [];
status.textContent = "salvo";
const look = () => { const t = elements.toast; seen.push(t && !t.hidden ? t.textContent : null); };
let timers = 0; globalThis.setTimeout = () => { timers += 1; }; globalThis.clearTimeout = () => {};
type("texto novo");
fire("htmx:sendError", {}); look();
fire("htmx:responseError", { xhr: { status: 409, responseText: "disco cheio", getResponseHeader: () => "text/plain" } }); look();
const timersWhileUnsaved = timers;
fire("htmx:afterRequest", { successful: true, elt: { querySelector: () => editor } }); look();
fire("htmx:sendError", {}); look();
console.log(JSON.stringify({ seen, status: status.textContent, timersWhileUnsaved }));""")
    assert result["seen"] == ["não salvo", "não salvo (disco cheio)", None, "sem resposta"]
    assert result["status"] == "" and result["timersWhileUnsaved"] == 0


def test_refusal_shows_the_reason_and_a_failure_shows_the_code():
    result = run("""
const seen = [], answer = (status, text, type) => {
  fire("htmx:responseError", { xhr: { status, responseText: text, getResponseHeader: () => type } });
  seen.push(elements.toast.textContent);
};
globalThis.setTimeout = () => {}; globalThis.clearTimeout = () => {};
answer(400, "não é um zip válido", "text/plain; charset=utf-8");
answer(500, "Internal Server Error", "text/plain; charset=utf-8");
answer(404, "<p>x</p>", "text/html");
console.log(JSON.stringify(seen));""")
    assert result == ["não é um zip válido", "falhou 500", "falhou 404"]


@pytest.mark.parametrize("saves, expected", [(True, "/proposals/1"), (False, "/p/x")])
def test_typed_text_is_saved_before_going_to_the_result(saves, expected):
    result = run("""
element("editor-form").getAttribute = () => "/p/x/s/1/save";
window.location = { href: "/p/x" };
let stopped = 0, link = null;
const job = { dataset: { open: "abrir" }, classList: { contains: (c) => c === "job", remove() {} }, replaceChildren: (a) => { link = a; } };
const done = () => handlers["htmx:beforeOnLoad"].forEach((fn) => fn({ preventDefault: () => { stopped += 1; },
  detail: { elt: job, xhr: { getResponseHeader: () => "/proposals/1" } } }));
done();  // nothing typed: htmx follows the address by itself
const untouched = stopped;
const asked = [];
globalThis.htmx = { ajax: (verb, path) => { asked.push(verb + " " + path);
  if (SAVES) fire("htmx:afterRequest", { successful: true, elt: { querySelector: () => editor } });
  return Promise.resolve(); } };
type("digitado durante a espera");
done();
setTimeout(() => console.log(JSON.stringify({ untouched, stopped, asked, at: window.location.href, link: link && link.href })), 5);
""".replace("SAVES", str(saves).lower()))
    assert result["untouched"] == 0 and result["stopped"] == 1
    assert result["asked"] == ["POST /p/x/s/1/save"] and result["at"] == expected
    assert result["link"] == (None if saves else "/proposals/1")
