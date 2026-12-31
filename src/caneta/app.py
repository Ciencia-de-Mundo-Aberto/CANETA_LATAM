"""CANETA web app (FastAPI + Jinja2 + htmx), served only on 127.0.0.1."""

from __future__ import annotations

import html
import secrets
import shutil
import tempfile
from datetime import date
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import (
    __version__,
    ai_text,
    authors,
    checkpoint,
    config,
    discovery,
    example,
    export,
    extras,
    i18n,
    ingest,
    jobs,
    journals,
    manuscript_checks,
    manuscript_import,
    merge,
    norms,
    overview,
    prepare,
    references,
    semantic,
    sheet,
    style,
    writing,
)
from . import project as store
from .llm import registry
from .llm.base import NoLLM
from .review import rounds
from .review.schemas import LABELS, PRIORITIES, ROLES
from .sections import COMPARE_KINDS, ENRICH_KINDS, KINDS, STATES, StateError

HERE = Path(__file__).parent
COOKIE = "caneta_session"
PROPOSALS: dict[str, dict] = {}
SEARCHES: dict[str, dict] = {}  # {"papers", "query", "failed": sources that gave no answer, "errors"}


def create_app(token: str | None = None) -> FastAPI:
    app = FastAPI(title="CANETA", version=__version__, docs_url=None, redoc_url=None)
    app.state.token = token
    app.mount("/static", StaticFiles(directory=HERE / "web" / "static"), name="static")
    templates = Jinja2Templates(directory=HERE / "web" / "templates")

    # ------------------------------------------------------------------ session guard (other sites can't drive the app)
    @app.middleware("http")
    async def guard(request: Request, call_next):
        tok = app.state.token
        path = request.url.path
        if tok and not path.startswith("/static") and path != "/auth":
            if not secrets.compare_digest(request.cookies.get(COOKIE, ""), tok):
                return HTMLResponse("<h1>CANETA</h1><p>Abra a CANETA pelo comando <code>caneta</code> "
                                    "(ele abre o navegador com a sessão correta).</p>", status_code=401)
        return await call_next(request)

    @app.get("/auth")
    def auth(t: str = ""):
        if not app.state.token or not secrets.compare_digest(t, app.state.token):
            return HTMLResponse("sessão inválida", status_code=401)
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(COOKIE, t, httponly=True, samesite="strict")
        return resp

    def render(request: Request, name: str, **ctx):
        cfg = config.load()
        ctx.setdefault("cfg", cfg)
        ctx.update(t=i18n.translator(cfg.lang), offered_edit=rounds.offered_edit, version=__version__, request=request, KINDS=KINDS, STATES=STATES,
                   PROVIDERS=registry.PROVIDERS, asset_v=_asset_version())
        return templates.TemplateResponse(request, name, ctx)

    def to(url: str) -> Response:
        """Redirect that also works for htmx requests."""
        resp = Response(status_code=204)
        resp.headers["HX-Redirect"] = url
        return resp

    def refused(why) -> PlainTextResponse:
        """An action that could not be done: caneta.js shows the reason."""
        return PlainTextResponse(str(why), status_code=400)

    def provider():
        return registry.build()

    def autosave(proj, sid: str, text: str | None) -> None:
        """Action buttons send the editor content: save it first so nothing typed is lost."""
        if text is not None and proj.section(sid).state != "approved" and text != proj.read_section(sid):
            proj.write_section(sid, text, "edicao do autor")

    def job_response(request: Request, job: jobs.Job):
        return render(request, "partials/job.html", job=job)

    def section_key(slug: str, sid: str) -> str:
        return f"{slug}/{sid}"

    # ------------------------------------------------------------------ home / setup
    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        cfg = config.load()
        if not cfg.setup_done:  # the first time: everything works with the defaults, in the language of the browser
            cfg.lang = i18n.preferred(request.headers.get("accept-language", ""))
            cfg.setup_done = True
            config.save(cfg)
        shown = [p for p in store.list_projects() if not p.data.get("example")]
        return render(request, "home.html", projects=shown, sample=example.points(cfg.lang),
                      stays=not style.goes_to() and (cfg.provider == "none" or cfg.provider == "ollama"
                                                          and not config.away(cfg.base_url)))

    @app.get("/sobre", response_class=HTMLResponse)
    def about(request: Request):
        lang = config.load().lang
        return render(request, "about.html", about_html=_markdown_html(f"about_{lang}.md"),
                      manifesto_html=_markdown_html("MANIFESTO.md"))

    # ------------------------------------------------------------------ optional local features
    @app.post("/extras/ocr", response_class=HTMLResponse)
    def extras_ocr(request: Request):
        def work(job):
            job.say(f"Instalando o OCR ({extras.OCR_SIZE}); só é preciso para PDFs digitalizados…")
            extras.install_ocr(job.say)
            job.next_url = "/setup?ok=ocr#recursos"

        return job_response(request, jobs.start("Ativar OCR", work))

    @app.post("/extras/semantic", response_class=HTMLResponse)
    def extras_semantic(request: Request):
        def work(job):
            job.say(f"Ativando a busca por significado ({extras.SEMANTIC_SIZE} no total)…")
            semantic.enable(job.say)
            job.next_url = "/setup?ok=semantic#recursos"

        return job_response(request, jobs.start("Ativar busca por significado", work))

    @app.post("/extras/semantic/off")
    def extras_semantic_off():
        semantic.disable()
        return to("/setup?off=semantic#recursos")

    @app.post("/setup/assisted")
    def setup_assisted(request: Request, on: str = Form(""), confirmed: str = Form("")):
        if on and not confirmed:  # first what it means: the mode is still off
            return render(request, "partials/assisted.html", asking=True)
        cfg = config.load()
        cfg.assisted = bool(on)
        config.save(cfg)
        # the number makes the browser load the page again instead of only jumping to #assistido
        return to(f"/setup?assistido={secrets.token_hex(2)}#assistido")

    @app.get("/setup", response_class=HTMLResponse)
    def setup(request: Request):
        return render(request, "setup.html", clis=registry.detect_clis(), ocr_available=extras.ocr_available(),
                      semantic_ready=semantic.ready(), semantic_on=semantic.enabled(),
                      OCR_SIZE=extras.OCR_SIZE, SEMANTIC_SIZE=extras.SEMANTIC_SIZE,
                      has_key={p: bool(config.get_secret(p)) for p, s in registry.PROVIDERS.items() if s["needs_key"]})

    @app.post("/setup/lang")
    def setup_lang(lang: str = Form(...), back: str = Form("")):
        cfg = config.load()
        cfg.lang = lang if lang in config.LANGS else "pt_BR"
        config.save(cfg)
        return to("/" if back == "home" else "/setup")

    @app.post("/setup/test", response_class=HTMLResponse)
    def setup_test(request: Request, provider_id: str = Form(...), model: str = Form(""), api_key: str = Form(""),
                   base_url: str = Form("")):
        key = api_key or config.get_secret(provider_id)
        prov = registry.build(provider_id, model=model or None, base_url=base_url or None, api_key=key)
        result = registry.test_connection(prov)
        return render(request, "partials/test_result.html", result=result)

    @app.post("/setup/models", response_class=HTMLResponse)
    def setup_models(request: Request, provider_id: str = Form(...), api_key: str = Form(""), base_url: str = Form(""),
                     test: str = Form("")):
        key = api_key or config.get_secret(provider_id)
        try:
            models = registry.list_models(provider_id, api_key=key, base_url=base_url or None)
        except Exception as exc:  # noqa: BLE001
            return render(request, "partials/test_result.html", result={"ok": False, "message": str(exc)})
        tested = registry.test_models(provider_id, models[:8], api_key=key) if test else []
        return render(request, "partials/models.html", models=models, tested=tested, provider_id=provider_id)

    @app.post("/setup/save")
    def setup_save(lang: str = Form("pt_BR"), provider_id: str = Form("none"), model: str = Form(""),
                   api_key: str = Form(""), base_url: str = Form(""), languagetool: str = Form("off"),
                   projects_dir: str = Form("")):
        cfg = config.load()
        cfg.lang = lang if lang in config.LANGS else "pt_BR"
        cfg.provider = provider_id if provider_id in registry.PROVIDERS else "none"
        cfg.model = model or registry.PROVIDERS[cfg.provider]["default_model"]
        cfg.base_url = base_url
        cfg.languagetool = languagetool if languagetool in ("off", "public", "local") else "off"
        if projects_dir.strip():
            cfg.projects_dir = projects_dir.strip()
        cfg.setup_done = True
        if api_key.strip():
            config.set_secret(cfg.provider, api_key.strip())
        config.save(cfg)
        return to("/")

    # ------------------------------------------------------------------ projects
    @app.post("/projects/new")
    def project_new(title: str = Form(...), lang: str = Form("pt_BR"), structure: str = Form("imrad")):
        proj = store.create(title, lang=lang, mode="B", structure=structure)
        return to(f"/p/{proj.slug}")

    @app.post("/projects/example")
    def project_example():
        return to(f"/p/{example.open_project(config.load().lang).slug}/overview")

    @app.post("/projects/import")
    async def project_import(file: UploadFile = File(...), lang: str = Form("auto")):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / Path(file.filename or "artigo.docx").name
            path.write_bytes(await file.read())
            try:
                proj = manuscript_import.import_article(path, lang=lang)
            except (manuscript_import.ImportError_, ingest.IngestError) as exc:
                return refused(exc)
            except Exception as exc:  # noqa: BLE001 - pandoc, a damaged file...: the author needs the reason
                return refused(i18n.tr("import_failed", error=str(exc).strip()[:300] or type(exc).__name__))
        return to(f"/p/{proj.slug}/overview")

    @app.post("/projects/checkpoint")
    async def project_checkpoint(file: UploadFile = File(...)):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.caneta"
            path.write_bytes(await file.read())
            try:
                proj = checkpoint.import_(path)
            except checkpoint.CheckpointError as exc:
                return refused(exc)
        return to(f"/p/{proj.slug}")

    @app.post("/p/{slug}/import-report/dismiss", response_class=HTMLResponse)
    def import_report_dismiss(slug: str):
        proj = store.load(slug)
        proj.data["import_report"] = None
        proj.save()
        return HTMLResponse("")

    @app.get("/p/{slug}")
    def project_open(slug: str):
        """An article that came ready opens on the overview; one being written, on the section that comes next."""
        if store.load(slug).mode == "A":
            return RedirectResponse(f"/p/{slug}/overview", status_code=303)
        return project_sections(slug)

    def thousands(n: int, lang: str) -> str:
        return f"{n:,}" if lang == "en" else f"{n:,}".replace(",", ".")

    @app.get("/p/{slug}/overview", response_class=HTMLResponse)
    def overview_page(request: Request, slug: str):
        proj = store.load(slug)
        found, aside = overview.points(proj)
        items = prepare.checklist(proj)
        return render(request, "overview.html", proj=proj, found=found, aside=aside, first=overview.first(found),
                      subjects=overview.by_subject(found), urgent=sum(p["urgent"] for p in found), words=thousands(overview.words(proj), config.load().lang),
                      empty=not any(proj.read_section(s.id).strip() for s in proj.sections),
                      journals=journals.suggest_for(journal_text(proj), k=3), journal_day=journals.day,
                      todo=[i for i in items if i["state"] == "todo"], check=[i for i in items if i["state"] == "check"])

    @app.get("/p/{slug}/sheet", response_class=HTMLResponse)
    def sheet_page(request: Request, slug: str):
        proj, lang = store.load(slug), config.load().lang
        return render(request, "sheet.html", proj=proj, today=journals.day(date.today().isoformat(), lang),
                      words=thousands(overview.words(proj), lang),
                      empty=not any(proj.read_section(s.id).strip() for s in proj.sections), **sheet.of(proj))

    @app.post("/p/{slug}/overview/aside")
    def overview_aside(slug: str, mark: str = Form("")):
        proj = store.load(slug)
        if mark:
            overview.set_aside(proj, mark[:5000])
        else:
            overview.bring_back(proj)
        return to(f"/p/{slug}/overview")

    @app.get("/p/{slug}/sections")
    def project_sections(slug: str):
        proj = store.load(slug)
        sec = proj.next_open_section() or (proj.sections[0] if proj.sections else None)
        return RedirectResponse(f"/p/{slug}/s/{sec.id}" if sec else f"/p/{slug}/references", status_code=303)

    # ------------------------------------------------------------------ section workspace
    @app.get("/p/{slug}/s/{sid}", response_class=HTMLResponse)
    def workspace(request: Request, slug: str, sid: str):
        proj = store.load(slug)
        sec = proj.section(sid)
        text = proj.read_section(sid)
        latest = rounds.latest(proj, sid)
        if latest:
            rounds.mark_stale(text, latest["groups"])
        refs = proj.references()
        return render(request, "workspace.html", proj=proj, sec=sec, text=text, latest=latest,
                      ai_sentences=ai_text.still_there(proj, sid, text),
                      running=jobs.running(section_key(slug, sid)),
                      history=proj.history(sid)[:30], refs=refs, cited=set(references.cited_keys(proj.read_section(sid))),
                      roles=ROLES, enrich=sec.kind in ENRICH_KINDS, compare=sec.kind in COMPARE_KINDS,
                      fulltext_keys=[r["id"] for r in refs if (r.get("caneta") or {}).get("fulltext") in
                                     ("pdf-layout", "pdf-plain-text", "pdf-ocr")],
                      has_sources=bool(writing.board(proj, sid, "fontes")),
                      has_comparison=bool(writing.board(proj, sid, "comparacao")),
                      next_sec=proj.next_open_section(), ref_label=references.label, LABELS=LABELS,
                      PRIORITIES=PRIORITIES)

    @app.post("/p/{slug}/s/{sid}/save", response_class=HTMLResponse)
    def section_save(request: Request, slug: str, sid: str, text: str = Form("")):
        proj = store.load(slug)
        try:
            proj.write_section(sid, text, "edicao do autor")
        except Exception as exc:  # noqa: BLE001
            # an error status, so the page keeps the text marked as unsaved and warns the author
            return PlainTextResponse(str(exc), status_code=409)
        t = i18n.translator(config.load().lang)
        return HTMLResponse(f"<span class='ok'>{t('saved')}</span>")

    @app.post("/p/{slug}/sections/add")
    def section_add(slug: str, title: str = Form(...), kind: str = Form("")):
        proj = store.load(slug)
        sec = proj.add_section(title, kind or None)
        return to(f"/p/{slug}/s/{sec.id}")

    @app.post("/p/{slug}/s/{sid}/meta")
    def section_meta(slug: str, sid: str, title: str = Form(""), kind: str = Form("")):
        store.load(slug).update_section_meta(sid, title, kind)
        return to(f"/p/{slug}/s/{sid}")

    @app.post("/p/{slug}/s/{sid}/move")
    def section_move(slug: str, sid: str, delta: int = Form(...)):
        store.load(slug).move_section(sid, delta)
        return to(f"/p/{slug}/s/{sid}")

    @app.post("/p/{slug}/s/{sid}/delete")
    def section_delete(slug: str, sid: str):
        store.load(slug).delete_section(sid)
        return to(f"/p/{slug}")

    @app.post("/p/{slug}/s/{sid}/approve", response_class=HTMLResponse)
    def section_approve(request: Request, slug: str, sid: str, text: str = Form(None)):
        proj = store.load(slug)
        autosave(proj, sid, text)
        rounds.approve(proj, sid)
        nxt = proj.next_open_section()
        return to(f"/p/{slug}/s/{nxt.id}" if nxt else f"/p/{slug}/journal")

    @app.post("/p/{slug}/s/{sid}/reopen")
    def section_reopen(slug: str, sid: str):
        proj = store.load(slug)
        proj.snapshot(sid, "reaberta")
        proj.set_state(sid, "revising")
        return to(f"/p/{slug}/s/{sid}")

    @app.post("/p/{slug}/s/{sid}/restore")
    def section_restore(slug: str, sid: str, file: str = Form(...)):
        store.load(slug).restore(sid, file)
        return to(f"/p/{slug}/s/{sid}")

    @app.get("/p/{slug}/s/{sid}/history/{file}", response_class=HTMLResponse)
    def section_history_view(request: Request, slug: str, sid: str, file: str):
        proj = store.load(slug)
        old = (proj.path / "history" / sid / Path(file).name).read_text(encoding="utf-8")
        return render(request, "partials/history_view.html", diff=writing.diff_html(old, proj.read_section(sid)),
                      file=Path(file).name, slug=slug, sid=sid)

    # ------------------------------------------------------------------ review
    @app.post("/p/{slug}/s/{sid}/review", response_class=HTMLResponse)
    def section_review(request: Request, slug: str, sid: str, adversary: str = Form(""), reader: str = Form(""),
                       text: str = Form(None)):
        busy = jobs.running(section_key(slug, sid))
        if busy:  # one task per section: a second click shows the running one
            return job_response(request, busy)
        proj = store.load(slug)
        autosave(proj, sid, text)

        def work(job):
            data = rounds.run_round(proj, sid, provider(), include_adversary=bool(adversary),
                                    include_reader=bool(reader), on_log=job.say)
            # the query string forces a real reload (a hash-only change would just scroll)
            job.next_url = f"/p/{slug}/s/{sid}?rodada={data['round']}#revisao"

        return job_response(request, jobs.start("Revisão da seção", work, key=section_key(slug, sid)))

    @app.post("/p/{slug}/s/{sid}/decide", response_class=HTMLResponse)
    def section_decide(request: Request, slug: str, sid: str, number: int = Form(...), group: str = Form(...),
                       action: str = Form(...), replace: str = Form(None), reason: str = Form(None)):
        proj = store.load(slug)
        error = None
        try:
            g = rounds.decide(proj, sid, number, group, action, replace, reason)
        except rounds.ReviewError as exc:
            error = str(exc)
            g = next(x for x in rounds.load_round(proj, sid, number)["groups"] if x["id"] == group)
        rounds.mark_stale(proj.read_section(sid), [g])
        changed_text = action in ("accept", "edit") and not error and bool(rounds.offered_edit(g) or action == "edit")
        resp = render(request, "partials/group_card.html", g=g, number=number, slug=slug, sid=sid, error=error,
                      roles=ROLES, refresh=changed_text)
        if changed_text:
            resp.headers["HX-Refresh"] = "true"  # the editor must show the corrected text
        return resp

    # ------------------------------------------------------------------ AI writing proposals (assisted mode only)
    def _proposal_job(request, slug, sid, title, fn, *args, text: str | None = None):
        if not config.load().assisted:
            return HTMLResponse(f"<div class='notice warn'>{i18n.tr('assisted_only')}</div>")
        busy = jobs.running(section_key(slug, sid))
        if busy:
            return job_response(request, busy)
        proj = store.load(slug)
        autosave(proj, sid, text)

        def work(job):
            prop = fn(proj, sid, provider(), *args, on_log=job.say)
            pid = secrets.token_hex(6)
            PROPOSALS[pid] = {"slug": slug, **prop.as_dict()}
            job.next_url = f"/proposals/{pid}"

        return job_response(request, jobs.start(title, work, key=section_key(slug, sid)))

    @app.post("/p/{slug}/s/{sid}/fix", response_class=HTMLResponse)
    def section_fix_finding(request: Request, slug: str, sid: str, number: int = Form(...), group: str = Form(...)):
        """'Concordo (corrigir com IA)' on a review card: proposal → diff → the author accepts."""
        proj = store.load(slug)
        g = next((x for x in rounds.load_round(proj, sid, number)["groups"] if x["id"] == group), None)
        if g is None:
            return HTMLResponse("<div class='notice err'>apontamento não encontrado</div>", status_code=404)
        return _proposal_job(request, slug, sid, "Correção do apontamento com IA", writing.fix_finding, g, number)

    @app.post("/p/{slug}/s/{sid}/polish", response_class=HTMLResponse)
    def section_polish(request: Request, slug: str, sid: str, extra: str = Form(""), text: str = Form(None)):
        return _proposal_job(request, slug, sid, "Formatar e polir", writing.polish, extra, text=text)

    @app.post("/p/{slug}/s/{sid}/edit", response_class=HTMLResponse)
    def section_edit(request: Request, slug: str, sid: str, instruction: str = Form(...), selection: str = Form(""),
                     text: str = Form(None)):
        return _proposal_job(request, slug, sid, "Edição pontual", writing.interactive_edit, instruction, selection,
                             text=text)

    # ------------------------------------------------------------------ what the sources say (the author writes)
    def _board_job(request, slug, sid, title, fn, path, keys, text):
        busy = jobs.running(section_key(slug, sid))
        if busy:
            return job_response(request, busy)
        proj = store.load(slug)
        autosave(proj, sid, text)

        def work(job):
            fn(proj, sid, provider(), keys, on_log=job.say)
            job.next_url = f"/p/{slug}/s/{sid}/{path}"

        return job_response(request, jobs.start(title, work, key=section_key(slug, sid)))

    @app.post("/p/{slug}/s/{sid}/sources", response_class=HTMLResponse)
    def section_sources(request: Request, slug: str, sid: str, keys: list[str] = Form([]), text: str = Form(None)):
        return _board_job(request, slug, sid, i18n.tr("tool_sources"), writing.suggest_sources, "sources", keys, text)

    @app.post("/p/{slug}/s/{sid}/comparison", response_class=HTMLResponse)
    def section_comparison(request: Request, slug: str, sid: str, keys: list[str] = Form([]), text: str = Form(None)):
        return _board_job(request, slug, sid, i18n.tr("tool_table"), writing.compare_table, "comparison", keys, text)

    @app.get("/p/{slug}/s/{sid}/sources", response_class=HTMLResponse)
    def sources_view(request: Request, slug: str, sid: str, error: str = ""):
        return _board_page(request, slug, sid, "fontes", "sources.html", error=error)

    @app.get("/p/{slug}/s/{sid}/comparison", response_class=HTMLResponse)
    def comparison_view(request: Request, slug: str, sid: str):
        return _board_page(request, slug, sid, "comparacao", "comparison.html")

    def _board_page(request, slug, sid, name, template, **ctx):
        proj = store.load(slug)
        data = writing.board(proj, sid, name)
        if not data:
            return RedirectResponse(f"/p/{slug}/s/{sid}", status_code=303)
        groups: dict[str, list[dict]] = {}
        for item in data.get("items", []):
            groups.setdefault(item["sentence"], []).append(item)
        return render(request, template, proj=proj, sec=proj.section(sid), board=data, groups=groups,
                      text=proj.read_section(sid),
                      labels={r["id"]: references.label(r) for r in proj.references()},
                      cited_keys=references.cited_keys, mark_numbers=writing.mark_numbers, **ctx)

    @app.post("/p/{slug}/s/{sid}/cite", response_class=HTMLResponse)
    def section_cite(request: Request, slug: str, sid: str, sentence: str = Form(...), key: str = Form(...)):
        """The author picked a source for a sentence, on the page that shows what the source says."""
        error = ""
        try:
            writing.cite(store.load(slug), sid, sentence.replace("\r\n", "\n"), key)
        except writing.WritingError as exc:
            error = str(exc)
        except StateError:
            error = i18n.tr("approved_notice")
        return _board_page(request, slug, sid, "fontes", "sources.html", error=error)

    @app.post("/p/{slug}/s/{sid}/enrich", response_class=HTMLResponse)
    def section_enrich(request: Request, slug: str, sid: str, keys: list[str] = Form([]), text: str = Form(None)):
        return _proposal_job(request, slug, sid, "Citações na introdução", writing.enrich_intro, keys, text=text)

    @app.post("/p/{slug}/s/{sid}/compare", response_class=HTMLResponse)
    def section_compare(request: Request, slug: str, sid: str, keys: list[str] = Form([]), text: str = Form(None)):
        return _proposal_job(request, slug, sid, "Comparação com a literatura", writing.compare_results, keys,
                             text=text)

    def _follow_author(proj, prop: dict, proposed: str) -> bool:
        """The section changed since the proposal was made: put the proposal on top of the author's text, which
        wins where both changed the same sentence. True when it had changed."""
        current = proj.read_section(prop["section_id"])
        if current == prop["original"]:
            return False
        merged, left_out = merge.merge(prop["original"], current, proposed)
        prop.update(original=current, proposed=merged, changed=True, rev=prop.get("rev", 0) + 1,
                    left_out=prop.get("left_out", []) + left_out)
        return True

    @app.get("/proposals/{pid}", response_class=HTMLResponse)
    def proposal_view(request: Request, pid: str):
        prop = PROPOSALS.get(pid)
        if not prop:
            return RedirectResponse("/", status_code=303)
        proj = store.load(prop["slug"])
        _follow_author(proj, prop, prop["proposed"])
        return render(request, "proposal.html", pid=pid, prop=prop, proj=proj, sec=proj.section(prop["section_id"]),
                      diff=writing.diff_html(prop["original"], prop["proposed"]))

    @app.post("/proposals/{pid}/accept")
    def proposal_accept(pid: str, text: str = Form(None), rev: int = Form(None)):
        prop = PROPOSALS.get(pid)
        if not prop:
            return to("/")
        proj = store.load(prop["slug"])
        sid = prop["section_id"]
        final = (text if text is not None else prop["proposed"]).replace("\r\n", "\n")
        if _follow_author(proj, prop, final) or (rev is not None and rev != prop.get("rev", 0)):
            return to(f"/proposals/{pid}")  # nothing was written: show the text with the author's changes first
        proj.write_section(sid, final, f"ia {prop['kind']} aceita")
        PROPOSALS.pop(pid, None)
        ai_text.record(proj, sid, prop["kind"], prop["provider"], prop["model"], final, prop["original"])
        if prop.get("review"):  # a review finding fixed by the AI: the card shows it as edited
            rounds.decide(proj, sid, prop["review"]["number"], prop["review"]["group"], "ai_fix")
        new_state = {"polish": "polished", "enrich": "enriched", "compare": "enriched"}.get(prop["kind"])
        if new_state and proj.section(sid).state in ("draft", "polished"):
            proj.set_state(sid, new_state)
        return to(f"/p/{prop['slug']}/s/{sid}")

    @app.post("/proposals/{pid}/discard")
    def proposal_discard(pid: str):
        prop = PROPOSALS.pop(pid, None)
        return to(f"/p/{prop['slug']}/s/{prop['section_id']}" if prop else "/")

    # ------------------------------------------------------------------ references, material, MCP
    @app.get("/p/{slug}/references", response_class=HTMLResponse)
    def references_page(request: Request, slug: str, q: str = ""):
        proj = store.load(slug)
        intro = next((proj.read_section(s.id) for s in proj.sections if s.kind == "intro"), "")
        refs = proj.references()
        basis = {r["id"]: discovery.basis_kind(proj, r) for r in refs}
        preview = {r["id"]: discovery.basis_preview(proj, r) for r in refs}
        return render(request, "references.html", proj=proj, refs=refs,
                      typed=(0, "") if refs else manuscript_checks.typed_list(proj), ref_label=references.label, basis=basis,
                      preview=preview,
                      missing=sum(1 for k in basis.values() if k == "Só o título"),
                      ocr_available=extras.ocr_available(), semantic_on=semantic.enabled(),
                      material=ingest.list_material(proj), q=q or proj.data.get("last_query", ""),
                      suggested=discovery.suggest_query(proj.title, intro))

    @app.post("/p/{slug}/search", response_class=HTMLResponse)
    def references_search(request: Request, slug: str, query: str = Form(...), year_from: str = Form(""),
                          sources: list[str] = Form(["scielo", "doaj"])):
        proj = store.load(slug)
        proj.data["last_query"] = query
        proj.save()

        def work(job):
            job.say("Buscando em SciELO e DOAJ (somente Diamond Open Access)…")
            res = discovery.search(proj, query, sources=sources or None,
                                   year_from=int(year_from) if year_from.isdigit() else None)
            sid = secrets.token_hex(6)
            errors = [str(e) for e in res.get("errors") or []]
            SEARCHES[sid] = {"papers": res.get("papers", []), "query": query, "errors": errors,
                             "failed": discovery.failed_sources(errors, sources)}
            job.say(f"{res.get('returned', 0)} artigo(s) encontrados; erros: {'; '.join(errors) or 'nenhum'}")
            job.next_url = f"/p/{slug}/search/{sid}"

        return job_response(request, jobs.start("Busca de literatura aberta", work))

    @app.get("/p/{slug}/search/{sid}", response_class=HTMLResponse)
    def references_results(request: Request, slug: str, sid: str):
        proj, found = store.load(slug), SEARCHES.get(sid)
        if found is None:  # CANETA was restarted: there is no result to show, which is not "nothing found"
            return RedirectResponse(f"/p/{slug}/references", status_code=303)
        return render(request, "search_results.html", proj=proj, search_id=sid, **found)

    @app.post("/p/{slug}/references/add")
    def references_add(slug: str, search_id: str = Form(...), picks: list[int] = Form([])):
        proj = store.load(slug)
        papers = (SEARCHES.get(search_id) or {}).get("papers", [])
        discovery.add_papers(proj, [papers[i] for i in picks if 0 <= i < len(papers)])
        return to(f"/p/{slug}/references")

    @app.post("/p/{slug}/references/fulltext", response_class=HTMLResponse)
    def references_fulltext(request: Request, slug: str, keys: list[str] = Form([]), ocr: str = Form("")):
        proj = store.load(slug)
        use_ocr = bool(ocr) and extras.ocr_available()

        def work(job):
            job.say(f"Baixando e convertendo {len(keys)} artigo(s) (≈5–20 s cada)…"
                    + (" Com OCR para PDFs digitalizados (≈10–15 s por página)." if use_ocr else ""))
            res = discovery.fetch_fulltext(proj, keys, ocr=use_ocr)
            job.say(f"Texto completo obtido: {res.get('with_fulltext', 0)}; sem PDF: {res.get('no_pdf_found', 0)}")
            job.next_url = f"/p/{slug}/references"

        return job_response(request, jobs.start("Texto completo", work))

    @app.post("/p/{slug}/references/complete", response_class=HTMLResponse)
    def references_complete(request: Request, slug: str, keys: list[str] = Form([])):
        """Abstracts by DOI, page text for web references, open full text: for references without a basis."""
        proj = store.load(slug)

        def work(job):
            res = discovery.complete_references(proj, keys or None, fulltext=True, log=job.say)
            job.say(f"Resumos: {res['abstract']} · páginas: {res['page']} · textos completos: {res['fulltext']} · "
                    f"só o título: {len(res['missing'])}")
            job.next_url = f"/p/{slug}/references"

        return job_response(request, jobs.start("Completar referências", work))

    @app.post("/p/{slug}/references/delete")
    def references_delete(slug: str, key: str = Form(...)):
        proj = store.load(slug)
        with proj.lock:
            proj.save_references([r for r in proj.references() if r["id"] != key])
        return to(f"/p/{slug}/references")

    @app.post("/p/{slug}/material")
    async def material_upload(slug: str, files: list[UploadFile] = File(...)):
        proj = store.load(slug)
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for f in files:
                p = Path(tmp) / Path(f.filename or "arquivo").name
                p.write_bytes(await f.read())
                paths.append(p)
            try:
                ingest.add_material(proj, paths)
            except ingest.IngestError as exc:
                return refused(exc)
        return to(f"/p/{slug}/references")

    # ------------------------------------------------------------------ journal
    def journal_text(proj) -> str:
        """What is compared with the journals: the title and the sections that say what the article is about."""
        return proj.title + "\n" + "\n".join(proj.read_section(s.id) for s in proj.sections
                                             if s.kind in ("abstract", "intro", "conclusion"))

    @app.get("/p/{slug}/journal", response_class=HTMLResponse)
    def journal_page(request: Request, slug: str, region: str = "la", q: str = ""):
        proj = store.load(slug)
        chosen = journals.get((proj.journal or {}).get("id", ""))
        return render(request, "journal.html", proj=proj, found=journals.suggest_for(journal_text(proj), k=5, region=region),
                      region=region, q=q, named=journals.find(q), chosen=chosen, meta=journals.meta(),
                      journal_day=journals.day)

    @app.get("/p/{slug}/journal/status", response_class=HTMLResponse)
    def journal_status(request: Request, slug: str, id: list[str] = Query(default=[])):
        """The page shows the status of the list at once; this asks DOAJ and updates each journal on the screen."""
        rows = [r for r in map(journals.get, dict.fromkeys(id[:30])) if r]
        try:
            if asked := journals.to_ask(rows):
                store.load(slug).log("sent", to="doaj.org", what="issn", journals=asked)
            now = journals.doaj_status(rows)
        except Exception:  # noqa: BLE001 - no network, DOAJ down or changed: the dated list still stands
            now = None
        return render(request, "partials/journal_status.html", rows=rows, now=now, journal_day=journals.day)

    @app.post("/p/{slug}/journal", response_class=HTMLResponse)
    def journal_choose(request: Request, slug: str, journal_id: str = Form(...)):
        proj = store.load(slug)
        row = journals.get(journal_id)
        if not row:
            return to(f"/p/{slug}/journal")
        proj.data["journal"] = journals.profile(row)
        proj.save()
        proj.log("journal_chosen", journal=row["name"])
        if not journals.template_sources(journal_id):
            return to(f"/p/{slug}/export")

        def work(job):
            job.say("Baixando o template do site da revista…")
            files = journals.fetch_template(journal_id, proj.path / "templates")
            job.say(f"{len(files)} arquivo(s) de template salvos." if files else
                    "Não foi possível baixar o template; a exportação usa o estilo padrão.")
            job.next_url = f"/p/{slug}/export"

        return job_response(request, jobs.start("Template da revista", work))

    # ------------------------------------------------------------------ authors and affiliations
    def authors_render(request: Request, proj, rows=None, msg: str = "", err: bool = False):
        rows = authors.get(proj) if rows is None else rows
        blind = authors.blind(proj)
        return render(request, "authors.html", proj=proj, people=rows or [dict(authors.BLANK)], blind=blind,
                      leaks=authors.leaks(proj) if blind else [], msg=msg, msg_err=err,
                      has_source=(proj.path / "material" / "latex-source").is_dir())

    @app.get("/p/{slug}/authors", response_class=HTMLResponse)
    def authors_page(request: Request, slug: str):
        return authors_render(request, store.load(slug))

    @app.post("/p/{slug}/authors", response_class=HTMLResponse)
    async def authors_save(request: Request, slug: str):
        """One form, several buttons (save, add, remove:i, up:i, orcid:i, collect)."""
        proj = store.load(slug)
        form = await request.form()
        tr = i18n.translator(config.load().lang)
        cols = {k: form.getlist(k) for k in ("name", "affiliation", "email", "orcid")}
        corr = form.get("corresponding")
        rows = [{k: str(cols[k][i]).strip() if i < len(cols[k]) else "" for k in cols} | {"corresponding": str(i) == corr}
                for i in range(len(cols["name"]))]
        verb, _, arg = str(form.get("action") or "save").partition(":")
        idx = int(arg) if arg.isdigit() and int(arg) < len(rows) else None
        msg, err = tr("authors_saved"), False
        if verb == "add":
            rows.append(dict(authors.BLANK))
        elif verb == "remove" and idx is not None:
            rows.pop(idx)
        elif verb == "up" and idx:
            rows[idx - 1], rows[idx] = rows[idx], rows[idx - 1]
        elif verb == "orcid" and idx is not None:
            try:
                if authors.valid_orcid(rows[idx]["orcid"]):
                    proj.log("sent", to="orcid.org", what="orcid")
                found = authors.from_orcid(rows[idx]["orcid"])
                for k in ("name", "affiliation", "email"):
                    rows[idx][k] = rows[idx][k] or found[k]
                rows[idx]["orcid"] = found["orcid"]
                msg = tr("authors_orcid_ok", name=found["name"] or found["orcid"])
            except ValueError:
                msg, err = tr("authors_orcid_invalid"), True
            except Exception:  # noqa: BLE001 - offline / ORCID unavailable
                msg, err = tr("authors_orcid_failed"), True
        elif verb == "collect":
            found = authors.from_project_source(proj)
            rows = authors.merge(authors.normalize(rows), found)
            msg, err = (tr("authors_collected", n=len(found)), False) if found else (tr("authors_collect_none"), True)
        for r in rows:
            r["orcid"] = authors.valid_orcid(r["orcid"]) or r["orcid"]
        proj.data["authors"] = authors.normalize(rows)
        proj.data["blind"] = bool(form.get("blind"))
        proj.save()
        proj.log("authors_saved", authors=len(proj.data["authors"]), blind=proj.data["blind"], action=verb)
        return authors_render(request, proj, rows, msg, err)  # rows: keeps a blank row just added

    # ------------------------------------------------------------------ ready to submit?
    @app.get("/p/{slug}/prepare", response_class=HTMLResponse)
    def prepare_page(request: Request, slug: str):
        proj = store.load(slug)
        saved, used = proj.data.get("ai_declaration") or {}, prepare.usage(proj)
        return render(request, "prepare.html", proj=proj, items=prepare.checklist(proj), norms=prepare.get_norms(proj),
                      LIMITS=norms.LIMITS, STATEMENTS=norms.STATEMENTS, used=used, saved=bool(saved),
                      outdated=bool(saved) and saved.get("calls") != used["calls"],
                      declaration=saved.get("text") or prepare.declaration(proj), placed=prepare.declared_section(proj))

    @app.post("/p/{slug}/prepare/norms")
    async def prepare_norms(request: Request, slug: str):
        """Two buttons: read the pasted guidelines, or keep the limits as the author corrected them."""
        proj, form = store.load(slug), await request.form()
        text = str(form.get("norms_text") or "").replace("\r\n", "\n")
        if form.get("action") == "read":
            data = norms.read(text)
        else:
            data = {"limits": {k: int(v) for k in norms.LIMITS if (v := str(form.get(k) or "").strip()).isdigit()},
                    "languages": [x for x in ("pt", "es", "en") if x in form.getlist("languages")],
                    "blind": bool(form.get("blind")), "found": prepare.get_norms(proj)["found"],
                    "statements": [x for x in norms.STATEMENTS if x in form.getlist("statements")]}
        proj.data["norms"] = {"text": text, **data}
        proj.save()
        proj.log("norms_saved", limits=data["limits"], source=str(form.get("action") or "save"))
        return to(f"/p/{slug}/prepare?n={secrets.token_hex(2)}#normas")

    @app.post("/p/{slug}/prepare/declaration")
    def prepare_declaration(slug: str, text: str = Form(""), action: str = Form("save")):
        proj = store.load(slug)
        if action == "rebuild":
            proj.data["ai_declaration"] = None
        else:
            text = text.replace("\r\n", "\n")
            proj.data["ai_declaration"] = {"text": text, "calls": prepare.usage(proj)["calls"]}
        proj.save()
        if action == "insert":
            try:
                return to(f"/p/{slug}/s/{prepare.put_in_manuscript(proj, text).id}")
            except StateError:
                return HTMLResponse(f"<div class='notice err'>{i18n.tr('approved_notice')}</div>")
        return to(f"/p/{slug}/prepare?d={secrets.token_hex(2)}#declaracao")

    # ------------------------------------------------------------------ export / checkpoint / log
    @app.get("/p/{slug}/export", response_class=HTMLResponse)
    def export_page(request: Request, slug: str):
        proj = store.load(slug)
        return render(request, "export.html", proj=proj,
                      typed=(0, "") if proj.references() else manuscript_checks.typed_list(proj), warnings=export.warnings(proj), people=authors.get(proj),
                      has_tex=bool(shutil.which("tectonic") or shutil.which("xelatex")),
                      templates=[p.name for p in (proj.path / "templates").glob("*")] if (proj.path / "templates").is_dir()
                      else [])

    @app.post("/p/{slug}/csl")
    def export_csl(slug: str, csl: str = Form("apa")):
        proj = store.load(slug)
        proj.data["csl"] = csl if csl in export.STYLES else "apa"
        proj.save()
        return to(f"/p/{slug}/export")

    @app.get("/p/{slug}/export/{fmt}")
    def export_file(request: Request, slug: str, fmt: str, approved: int = 0):
        proj = store.load(slug)
        try:
            path = export.export(proj, fmt, only_approved=bool(approved))
        except Exception as exc:  # noqa: BLE001 - this is a link, so the reason needs a page of its own
            why = str(exc).strip()[:1500] or type(exc).__name__
            page = render(request, "error.html", proj=proj, message=why, back=f"/p/{slug}/export")
            page.status_code = 400
            return page
        return FileResponse(path, filename=path.name)

    @app.get("/p/{slug}/checkpoint")
    def checkpoint_file(slug: str, material: int = 1, pdfs: int = 0):
        proj = store.load(slug)
        out = proj.path.parent / ".checkpoints"
        out.mkdir(exist_ok=True)
        path = checkpoint.export(proj, out / f"{slug}.caneta", bool(material), bool(pdfs))
        return FileResponse(path, filename=path.name, media_type="application/zip")

    @app.get("/p/{slug}/log", response_class=HTMLResponse)
    def log_page(request: Request, slug: str):
        proj = store.load(slug)
        return render(request, "log.html", proj=proj, events=list(reversed(proj.events(500))),
                      ai=sheet.ai(proj), left=sheet.left(proj), since=not proj.data.get("departures"))

    # ------------------------------------------------------------------ jobs
    @app.get("/jobs/{job_id}", response_class=HTMLResponse)
    def job_status(request: Request, job_id: str):
        job = jobs.get(job_id)
        if job is None:
            return HTMLResponse("")
        if job.status == "done" and job.next_url:
            return to(job.next_url)
        return job_response(request, job)

    @app.exception_handler(NoLLM)
    def no_llm(request: Request, exc: NoLLM):
        return HTMLResponse(f"<div class='notice'>{exc}</div>", status_code=200)

    @app.exception_handler(rounds.ReviewError)
    def review_error(request: Request, exc: rounds.ReviewError):
        return refused(exc)

    @app.exception_handler(StateError)
    def approved_section(request: Request, exc: StateError):
        return refused(i18n.tr("approved_notice"))

    @app.exception_handler(store.ProjectError)
    def project_error(request: Request, exc: store.ProjectError):
        if request.headers.get("HX-Request"):
            return PlainTextResponse(str(exc), status_code=404)
        return HTMLResponse(f"<div class='notice err'>{html.escape(str(exc))}</div>", status_code=404)

    return app


def _markdown_html(name: str) -> str:
    """Render a bundled Markdown text (About page, MANIFESTO) with the embedded pandoc."""
    candidates = [HERE / "content" / name, HERE.parents[1] / name]  # wheel, then the source checkout
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        return ""
    return _render_md(str(path), path.stat().st_mtime)


@lru_cache(maxsize=16)
def _render_md(path: str, _mtime: float) -> str:
    import pypandoc

    return pypandoc.convert_file(path, "html", format="markdown", extra_args=["--wrap=none"])


def _asset_version() -> str:
    """Cache-busting token for caneta.css/js (changes whenever the files change)."""
    static = HERE / "web" / "static"
    return str(int(max((static / f).stat().st_mtime for f in ("caneta.css", "caneta.js"))))
