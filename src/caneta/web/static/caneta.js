/* CANETA front-end helpers: markdown editor, Ctrl+S, selection for prompt edits. */
window.caneta = (function () {
  let mde = null;

  // the text may come from an imported file or from an AI: the preview shows formatting only, never
  // scripts, forms, page styles or attributes that Alpine/htmx would run (x-*, @*, hx-*, data-hx-*)
  function cleanHtml(html) {
    if (typeof DOMPurify === "undefined") return "";
    return DOMPurify.sanitize(html, {
      USE_PROFILES: { html: true }, ALLOW_DATA_ATTR: false, SANITIZE_NAMED_PROPS: true,
      FORBID_TAGS: ["style", "form", "input", "button", "select", "textarea"], FORBID_ATTR: ["style"],
    });
  }

  function initEditor() {
    const area = document.getElementById("editor");
    if (!area || typeof EasyMDE === "undefined") return;
    mde = new EasyMDE({
      element: area,
      spellChecker: false,
      autoDownloadFontAwesome: false,
      status: ["words", "lines"],
      placeholder: area.dataset.placeholder || "",
      renderingConfig: { sanitizerFunction: cleanHtml },
      // text labels instead of FontAwesome icons: no external font download
      toolbar: [
        { name: "bold", action: EasyMDE.toggleBold, text: "B", title: "Negrito", className: "tb-bold" },
        { name: "italic", action: EasyMDE.toggleItalic, text: "I", title: "Itálico", className: "tb-italic" },
        { name: "heading", action: EasyMDE.toggleHeading3, text: "H", title: "Subtítulo" },
        "|",
        { name: "quote", action: EasyMDE.toggleBlockquote, text: "❝", title: "Citação em bloco" },
        { name: "ul", action: EasyMDE.toggleUnorderedList, text: "•", title: "Lista" },
        { name: "ol", action: EasyMDE.toggleOrderedList, text: "1.", title: "Lista numerada" },
        { name: "table", action: EasyMDE.drawTable, text: "▦", title: "Tabela" },
        "|",
        { name: "preview", action: EasyMDE.togglePreview, text: "👁", title: "Pré-visualizar", noDisable: true },
        { name: "side", action: EasyMDE.toggleSideBySide, text: "⇔", title: "Lado a lado", noDisable: true },
        { name: "full", action: EasyMDE.toggleFullScreen, text: "⛶", title: "Tela cheia", noDisable: true },
      ],
      forceSync: true,
    });
    markAiText();
    mde.codemirror.on("change", () => { area.value = mde.value(); dirty(true); });
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        htmx.trigger("#editor-form", "submit");
      }
    });
    window.addEventListener("beforeunload", (e) => { if (isDirty) { e.preventDefault(); e.returnValue = ""; } });
    document.body.addEventListener("htmx:beforeRequest", (e) => {
      // any action that includes #editor sends the current text: it is saved server-side first
      area.value = mde.value();
    });
    document.body.addEventListener("htmx:afterRequest", (e) => {
      if (e.detail.successful && e.detail.elt && e.detail.elt.querySelector && e.detail.elt.querySelector("#editor")) dirty(false);
      if (e.detail.successful && e.detail.requestConfig && e.detail.requestConfig.parameters && "text" in e.detail.requestConfig.parameters) dirty(false);
    });
  }

  // sentences accepted from the AI stay highlighted; typing inside one removes its mark
  function markAiText() {
    const data = document.getElementById("ai-sentences");
    if (!data) return;
    const doc = mde.codemirror.getDoc(), text = doc.getValue();
    for (const s of JSON.parse(data.textContent)) {
      const at = text.indexOf(s);
      if (at < 0) continue;
      const mark = doc.markText(doc.posFromIndex(at), doc.posFromIndex(at + s.length), { className: "ai-text" });
      const check = () => {
        const range = mark.find();
        if (range && doc.getRange(range.from, range.to) !== s) mark.clear();
      };
      mde.codemirror.on("change", check);
    }
  }

  // one task per section: while one runs (#job .running), the action buttons stay disabled
  function syncBusy() {
    const busy = !!document.querySelector(".job.running");  // #job or a review card's own slot
    document.querySelectorAll(".tool button, .busy-lock").forEach((b) => { b.disabled = busy; });
    const note = document.getElementById("busy-note");
    if (note) note.hidden = !busy;
  }
  document.addEventListener("DOMContentLoaded", syncBusy);
  document.addEventListener("htmx:afterSettle", syncBusy);
  document.addEventListener("htmx:beforeRequest", (e) => {
    const form = e.detail.elt && e.detail.elt.closest && e.detail.elt.closest(".tool, .busy-lock");
    if (form) document.querySelectorAll(".tool button, .busy-lock").forEach((b) => { b.disabled = true; });
  });

  // a failed click must never be silent (a 404 once left every review button doing nothing)
  function notify(msg, stays) {
    let toast = document.getElementById("toast");
    if (!toast) {
      toast = document.createElement("div");
      toast.id = "toast";
      toast.className = "notice err toast";
      document.body.appendChild(toast);
    }
    toast.textContent = msg;
    toast.onclick = () => { toast.hidden = true; };
    toast.hidden = false;
    clearTimeout(toast._t);
    if (!stays) toast._t = setTimeout(() => { toast.hidden = true; }, 8000);
  }
  document.addEventListener("htmx:responseError", (e) => {
    const xhr = e.detail.xhr, data = document.body.dataset;
    // the server explains a refusal in plain text (4xx); anything else is an unexpected failure
    const plain = xhr.status < 500 && (xhr.getResponseHeader("content-type") || "").startsWith("text/plain");
    if (!isDirty && plain && xhr.responseText) return notify(xhr.responseText, true);
    if (!isDirty) return notify((data.requestFailed || "Erro {status}").replace("{status}", xhr.status));
    notify(`${data.saveFailed} (${plain ? xhr.responseText : xhr.status})`, true);
  });
  // a task ended and its result is on another page: what was typed meanwhile is saved before going there
  document.addEventListener("htmx:beforeOnLoad", (e) => {
    const job = e.detail.elt, next = e.detail.xhr.getResponseHeader("HX-Redirect");
    if (!isDirty || !next || !job.classList.contains("job")) return;
    e.preventDefault();
    const form = document.getElementById("editor-form");
    const go = () => {
      if (!isDirty) { window.location.href = next; return; }
      const link = document.createElement("a");  // not saved (the reason is on the screen): the author decides
      link.href = next;
      link.textContent = job.dataset.open;
      job.classList.remove("running");
      job.replaceChildren(link);
      syncBusy();
    };
    htmx.ajax("POST", form.getAttribute("hx-post"), { source: form, target: "#save-status" }).then(go, go);
  });
  // no answer at all: the CANETA window was closed, or it stopped
  document.addEventListener("htmx:sendError", () => {
    notify(isDirty ? document.body.dataset.saveFailed : document.body.dataset.serverGone, isDirty);
  });

  let isDirty = false;
  function dirty(v) {
    const toast = document.getElementById("toast"), status = document.getElementById("save-status");
    if (v && status) status.textContent = "";  // "saved" is no longer true
    if (!v && isDirty && toast) toast.hidden = true;
    isDirty = v;
  }

  function fillSelection(form) {
    const field = form.querySelector("[name=selection]");
    if (field && mde) field.value = mde.codemirror.getSelection() || "";
  }

  return { initEditor, fillSelection };
})();
