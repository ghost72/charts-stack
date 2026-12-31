"""
charts-config - snippet/config UI for the charts-stack.

Two read-only tools carved out of charts-dashboard:
  - the source finder (Deezer playlist/artist search, Deezer genre catalog,
    Last.fm tag check) that builds ready charts-sync source snippets, and
  - the Energy channel browser that builds per-channel ENERGY_CHANNELS snippets
    and shows the live active status from charts-energy.

The source and Energy panels are read-only snippet builders. The artist-scenes
panel stores its local selection in the shared Charts directory. The page has
no Docker access and no restart button.

Password-protected (own CONFIG_* login + shared APP_USERS/APP_PASSWORD
fallback, identical mechanism to charts-dashboard). Data is loaded on demand,
not on a timer (no /api/status polling).
"""

import json
import logging
import os
import secrets

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import (HTMLResponse, JSONResponse, RedirectResponse,
                               Response)
from fastapi.staticfiles import StaticFiles

from . import (artist_scenes, audio, collector, config, convert, editor,
               env_editor, i18n, library, missing_songs, notification_settings, playlist_rules, song_mappings,
               sound_check, trash)

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("charts-config")

if not config.APP_USERS:
    raise RuntimeError(i18n.t("config.err.no_users"))
logger.info(i18n.t("config.log.login_active",
                    n=len(config.APP_USERS),
                    users=", ".join(sorted(config.APP_USERS))))

# --- Frontend i18n handoff -------------------------------------------------
# The browser receives a SUBSET of the central lang table (the config.ui.*
# keys), re-based to short keys. Mirrors the dashboard's dashboard.ui.* handoff.
_UI_PREFIX = "config.ui."


def _ui_strings() -> dict[str, str]:
    # i18n.ui_table(prefix) returns {FULL_KEY: value} for every key starting
    # with the prefix (English fallback already merged in). Re-base here so the
    # client calls t("finder.col.title"), not the full dotted path. The guard
    # (len(k) > len(_UI_PREFIX)) skips any stray prefix-only key defensively.
    strings = {k[len(_UI_PREFIX):]: v
               for k, v in i18n.ui_table(_UI_PREFIX).items()
               if len(k) > len(_UI_PREFIX)}
    # The donate footer's label is the SHARED stack key "dashboard.ui.donate.label"
    # (there is deliberately no separate config.ui.* copy, so i18n parity stays
    # unchanged). Surface it under the short client key "donate.label" the footer
    # markup references via data-i18n-html, matching the dashboard's handoff.
    strings["donate.label"] = i18n.t("dashboard.ui.donate.label")
    return strings


# Discreet donate footer, substituted into {{DONATE}} when CONFIG_DONATE is on
# (default). The label TEXT itself is populated client-side by the static sweep
# via data-i18n-html="donate.label"; the server only decides show/hide.
# NOTE (handle change): these two URLs are intentionally kept in sync with
# .github/FUNDING.yml by hand (GitHub reads FUNDING.yml statically). If the
# PayPal/Revolut handles ever change, update BOTH places.
_DONATE_FOOTER = (
    '<footer class="site-footer">'
    '<span class="donate">'
    '<span class="donate-label" data-i18n-html="donate.label"></span>'
    '<a href="https://paypal.me/rogerwyss" target="_blank" '
    'rel="noopener noreferrer">PayPal</a>'
    '<a href="https://revolut.me/rogerwyss" target="_blank" '
    'rel="noopener noreferrer">Revolut</a>'
    '</span>'
    '</footer>'
)

app = FastAPI(title="charts-config", docs_url=None, redoc_url=None)
_STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

# Sessions in memory: token -> username.
_sessions: dict[str, str] = {}


def _current_user(request: Request) -> str | None:
    token = request.cookies.get("session")
    return _sessions.get(token) if token else None


def _check_login(username: str, password: str) -> bool:
    expected = config.APP_USERS.get(username)
    if expected is None:
        secrets.compare_digest(password, password)
        return False
    return secrets.compare_digest(password, expected)


# --- Login ---

@app.get("/login", response_class=HTMLResponse)
async def login_page(error: str = ""):
    msg = (f'<div class="banner err">'
           f'{i18n.t("config.login.bad_credentials")}</div>'
           if error else "")
    return f"""<!DOCTYPE html><html lang="{i18n.active_lang()}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{i18n.t("config.login.doc_title")}</title>
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/static/style.css?v=config54"></head>
<body class="login"><div class="card">
<h1>{i18n.t("config.login.heading")}</h1><div class="sub">{i18n.t("config.login.prompt")}</div>
<form method="post" action="/login">
<label for="u">{i18n.t("config.login.user")}</label>
<input id="u" name="username" type="text" autofocus autocomplete="username">
<label for="p">{i18n.t("config.login.password")}</label>
<input id="p" name="password" type="password" autocomplete="current-password">
<button type="submit">{i18n.t("config.login.submit")}</button>
</form>{msg}</div></body></html>"""


@app.post("/login")
async def login(username: str = Form(""), password: str = Form("")):
    username = (username or "").strip()
    if _check_login(username, password):
        token = secrets.token_urlsafe(32)
        _sessions[token] = username
        logger.info(i18n.t("config.log.login_ok", user=username))
        resp = RedirectResponse(url="/", status_code=303)
        resp.set_cookie("session", token, httponly=True, samesite="lax",
                        max_age=60 * 60 * 24 * 30)
        return resp
    logger.warning(i18n.t("config.log.login_failed", user=username))
    return RedirectResponse(url="/login?error=1", status_code=303)


@app.get("/logout")
async def logout(request: Request):
    token = request.cookies.get("session")
    if token:
        _sessions.pop(token, None)
    resp = RedirectResponse(url="/login", status_code=303)
    resp.delete_cookie("session")
    return resp


# --- Main page + API ---

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    if not _current_user(request):
        return RedirectResponse(url="/login", status_code=303)
    footer_html = _DONATE_FOOTER if config.CONFIG_DONATE else ""
    with open(os.path.join(_STATIC_DIR, "index.html"), encoding="utf-8") as fh:
        html = (fh.read()
                .replace("{{LANG}}", i18n.active_lang())
                .replace("{{I18N}}", json.dumps(_ui_strings(), ensure_ascii=True))
                .replace("{{DONATE}}", footer_html))
    return HTMLResponse(html)


# --- Source finder (read-only, fail-open, auth-protected) ---

@app.get("/api/sources/deezer/playlists")
async def api_sources_deezer_playlists(request: Request, q: str = ""):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    return JSONResponse(collector.search_deezer_playlists(q))


@app.get("/api/sources/deezer/artists")
async def api_sources_deezer_artists(request: Request, q: str = ""):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    return JSONResponse(collector.search_deezer_artists(q))


@app.get("/api/mundart/artist-preview")
def api_mundart_artist_preview(request: Request, artist_id: str = ""):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    result = collector.deezer_artist_preview(artist_id)
    return JSONResponse(result, status_code=200 if result["ok"] else 404,
                        headers={"Cache-Control": "no-store"})


@app.get("/api/sources/deezer/genres")
async def api_sources_deezer_genres(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    return JSONResponse(collector.deezer_genres())


@app.get("/api/sources/lastfm/tag")
async def api_sources_lastfm_tag(request: Request, q: str = ""):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    return JSONResponse(collector.lastfm_tag_check(q))


@app.get("/api/sources/energy/channels")
async def api_sources_energy_channels(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    return JSONResponse(collector.energy_channels())


@app.get("/api/sources/apple/chart")
async def api_sources_apple_chart(request: Request, country: str = "ch", limit: int = 100):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    return JSONResponse(collector.apple_chart_check(country, limit))


def _artist_scene_error(err: "artist_scenes.ArtistSceneError") -> JSONResponse:
    if err.status >= 500:
        logger.error("Artist scene configuration failed: %s", err.code)
    return JSONResponse(
        status_code=err.status,
        content={"error": i18n.t(f"config.mundart.{err.code}")},
    )


async def _json_payload(
        request: Request,
        error_key: str = "config.mundart.invalid_payload") -> dict | JSONResponse:
    # Requiring JSON prevents browsers from submitting writes as simple form requests.
    media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        return JSONResponse(status_code=415, content={"error": i18n.t(error_key)})
    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse(
            status_code=400,
            content={"error": i18n.t(error_key)},
        )
    if not isinstance(payload, dict):
        return JSONResponse(
            status_code=400,
            content={"error": i18n.t(error_key)},
        )
    return payload


def _env_editor_error(err: "env_editor.EnvEditorError") -> JSONResponse:
    if err.status >= 500:
        logger.error("Environment editor failed: %s", err.code)
    return JSONResponse(
        status_code=err.status,
        content={"error": i18n.t(f"config.env.{err.code}")},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/notification-mode")
async def api_notification_mode_get(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    try:
        mode = notification_settings.read_mode(config.ARTIST_DATA_DIR)
    except (OSError, UnicodeError, ValueError):
        logger.exception("Could not read notification mode")
        return JSONResponse(status_code=500, content={"error": i18n.t("config.ui.notification.error")})
    return JSONResponse({"mode": mode}, headers={"Cache-Control": "no-store"})


@app.post("/api/notification-mode")
async def api_notification_mode_save(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    payload = await _json_payload(request)
    if isinstance(payload, JSONResponse):
        return payload
    mode = payload.get("mode")
    if not isinstance(mode, str) or mode not in ("all", "important", "missing"):
        return JSONResponse(status_code=400, content={"error": i18n.t("config.ui.notification.invalid")})
    try:
        notification_settings.write_mode(config.ARTIST_DATA_DIR, mode)
    except OSError:
        logger.exception("Could not save notification mode")
        return JSONResponse(status_code=500, content={"error": i18n.t("config.ui.notification.error")})
    return JSONResponse({"mode": mode}, headers={"Cache-Control": "no-store"})


@app.get("/api/env")
async def api_env_get(request: Request):
    if not _current_user(request):
        return JSONResponse(
            status_code=401,
            content={"error": i18n.t("config.api.not_authed")},
            headers={"Cache-Control": "no-store"},
        )
    try:
        return JSONResponse(env_editor.get_configuration(),
                            headers={"Cache-Control": "no-store"})
    except env_editor.EnvEditorError as err:
        return _env_editor_error(err)


@app.post("/api/env")
async def api_env_save(request: Request):
    username = _current_user(request)
    if not username:
        return JSONResponse(
            status_code=401,
            content={"error": i18n.t("config.api.not_authed")},
            headers={"Cache-Control": "no-store"},
        )
    payload = await _json_payload(request, "config.env.invalid_payload")
    if isinstance(payload, JSONResponse):
        payload.headers["Cache-Control"] = "no-store"
        return payload
    try:
        return JSONResponse(
            env_editor.save_configuration(payload, username),
            headers={"Cache-Control": "no-store"},
        )
    except env_editor.EnvEditorError as err:
        return _env_editor_error(err)


@app.post("/api/env/reveal")
async def api_env_reveal(request: Request):
    if not _current_user(request):
        return JSONResponse(
            status_code=401,
            content={"error": i18n.t("config.api.not_authed")},
            headers={"Cache-Control": "no-store"},
        )
    payload = await _json_payload(request, "config.env.invalid_payload")
    if isinstance(payload, JSONResponse):
        payload.headers["Cache-Control"] = "no-store"
        return payload
    try:
        return JSONResponse(env_editor.reveal_secret(payload),
                            headers={"Cache-Control": "no-store"})
    except env_editor.EnvEditorError as err:
        return _env_editor_error(err)


@app.get("/api/mundart/artists")
async def api_mundart_artists(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    try:
        return JSONResponse(artist_scenes.get_catalog())
    except artist_scenes.ArtistSceneError as err:
        return _artist_scene_error(err)


@app.get("/api/mundart/scene-playlists")
async def api_mundart_scene_playlists(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    try:
        return JSONResponse({**artist_scenes.list_scene_playlists(),
                             "catalog": artist_scenes.get_catalog()},
                            headers={"Cache-Control": "no-store"})
    except artist_scenes.ArtistSceneError as err:
        return _artist_scene_error(err)


@app.post("/api/mundart/scene-playlists")
async def api_mundart_scene_playlist_update(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    payload = await _json_payload(request)
    if isinstance(payload, JSONResponse):
        return payload
    try:
        if "mixed" in payload:
            result = artist_scenes.set_playlist_mixing(payload.get("name"), payload["mixed"])
        elif payload.get("delete") is True:
            result = artist_scenes.delete_scene_playlist(payload.get("name"))
        elif "new_scene" in payload:
            result = artist_scenes.rename_scene_playlist(payload.get("name"), payload["new_scene"])
        else:
            result = artist_scenes.set_scene_playlist_disabled(payload.get("name"), payload.get("disabled"))
        return JSONResponse(result,
            headers={"Cache-Control": "no-store"})
    except artist_scenes.ArtistSceneError as err:
        return _artist_scene_error(err)


@app.post("/api/genre-playlists")
async def api_genre_playlist_save(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    payload = await _json_payload(request)
    if isinstance(payload, JSONResponse):
        return payload
    try:
        if isinstance(payload, dict) and "sources" in payload:
            requested = payload["sources"]
            if not isinstance(requested, list):
                raise artist_scenes.ArtistSceneError("invalid_payload")
            provisional = [{"kind": item.get("kind"), "id": item.get("id"),
                            "name": item.get("name"), "limit": item.get("limit")}
                           for item in requested if isinstance(item, dict)]
            if (len(provisional) != len(requested)
                    or not playlist_rules.valid_genre_rules({"test": {"sources": provisional}})):
                raise artist_scenes.ArtistSceneError("invalid_payload")
            existing = (artist_scenes.get_catalog()["genre_playlists"].get(payload.get("name"), {})
                        if payload.get("replace") is True and isinstance(payload.get("name"), str)
                        else {})
            old_sources = existing.get("sources", [])
            if "genre_id" in existing:
                old_sources = [{"kind": "genre", "id": existing["genre_id"],
                                "name": existing["genre_name"]}]
            old = {(item["kind"], item["id"]): item["name"] for item in old_sources}
            genres = None
            for item in provisional:
                key = (item["kind"], item["id"])
                if key in old:
                    item["name"] = old[key]
                elif item["kind"] == "genre":
                    if genres is None:
                        genres = collector.deezer_genres()
                    if genres.get("ok") is not True:
                        raise artist_scenes.ArtistSceneError("genre_source_failed", 502)
                    genre = next((entry for entry in genres["genres"]
                                  if entry["id"] == item["id"] and entry["id"] != "0"), None)
                    if genre is None:
                        raise artist_scenes.ArtistSceneError("genre_unknown", 409)
                    item["name"] = genre["name"]
                elif item["kind"] == "playlist":
                    result = collector.deezer_playlist_info(item["id"])
                    if not result.get("ok"):
                        raise artist_scenes.ArtistSceneError("genre_source_failed", 502)
                    item["name"] = result["name"]
                else:
                    item["name"] = "Energy Xmas"
            return JSONResponse(artist_scenes.save_source_playlist(payload, provisional),
                                headers={"Cache-Control": "no-store"})
        if isinstance(payload, dict) and "genre_id" in payload:
            existing = (artist_scenes.get_catalog()["genre_playlists"].get(payload.get("name"))
                        if payload.get("replace") is True and isinstance(payload.get("name"), str)
                        else None)
            if existing and existing.get("genre_id") == payload["genre_id"]:
                genre = {"id": existing["genre_id"], "name": existing["genre_name"]}
            else:
                source = collector.deezer_genres()
                if source.get("ok") is not True:
                    raise artist_scenes.ArtistSceneError("genre_source_failed", 502)
                genre = next((entry for entry in source["genres"]
                              if entry["id"] == payload["genre_id"] and entry["id"] != "0"), None)
                if genre is None:
                    raise artist_scenes.ArtistSceneError("genre_unknown", 409)
            return JSONResponse(artist_scenes.save_deezer_genre_playlist(payload, genre),
                                headers={"Cache-Control": "no-store"})
        return JSONResponse(artist_scenes.save_genre_playlist(payload),
                            headers={"Cache-Control": "no-store"})
    except artist_scenes.ArtistSceneError as err:
        return _artist_scene_error(err)


@app.post("/api/mundart/settings")
async def api_mundart_settings(request: Request):
    username = _current_user(request)
    if not username:
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    payload = await _json_payload(request)
    if isinstance(payload, JSONResponse):
        return payload
    try:
        return JSONResponse(artist_scenes.save_settings(payload, username))
    except artist_scenes.ArtistSceneError as err:
        return _artist_scene_error(err)


@app.post("/api/mundart/artists/link")
async def api_mundart_artist_link(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    payload = await _json_payload(request)
    if isinstance(payload, JSONResponse):
        return payload
    key = payload.get("key")
    if not isinstance(key, str):
        return JSONResponse(
            status_code=400,
            content={"error": i18n.t("config.mundart.invalid_payload")},
        )
    verified = collector.verify_deezer_artist(payload.get("deezer_id"))
    if not verified["ok"]:
        return JSONResponse(status_code=verified["status"],
                            content={"error": verified["detail"]})
    try:
        return JSONResponse(artist_scenes.link_artist(
            key, verified["id"], verified["name"]))
    except artist_scenes.ArtistSceneError as err:
        return _artist_scene_error(err)


@app.post("/api/mundart/artists/add")
async def api_mundart_artist_add(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    payload = await _json_payload(request)
    if isinstance(payload, JSONResponse):
        return payload
    verified = collector.verify_deezer_artist(payload.get("deezer_id"))
    if not verified["ok"]:
        return JSONResponse(status_code=verified["status"],
                            content={"error": verified["detail"]})
    try:
        return JSONResponse(artist_scenes.add_manual_artist(
            verified["id"], verified["name"]))
    except artist_scenes.ArtistSceneError as err:
        return _artist_scene_error(err)


# --- Manual Tag Editor (auth-protected; in-place library tag/cover edits) ---
# The engine lives in editor.py; these routes only enforce auth, read the
# request, and map an EditorError's bare code + status onto a localized JSON
# error. An EditorError.code "foo" maps to the message key
# "config.tageditor.foo"; 401 reuses the shared config.api.not_authed key.


@app.get("/api/missing-songs")
async def api_missing_songs(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    try:
        return JSONResponse({"ok": True, "audio_enabled": config.TAGEDITOR_AUDIO_ENABLED,
                             **missing_songs.list_songs()})
    except (OSError, ValueError) as err:
        logger.error("Missing songs unavailable: %s", err)
        return JSONResponse(status_code=503, content={"error": i18n.t("config.ui.missing.error")})


@app.get("/api/missing-songs/search")
async def api_missing_search(request: Request, q: str = "", limit: int = 20):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    return JSONResponse({"ok": True, "results": editor.search(q, limit, exclude_samplers=True)})


@app.get("/api/sound-check")
async def api_sound_check(request: Request, view: str = "suspects"):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    if os.environ.get("UPGRADE_SOUND_CHECK_ENABLED", "0") != "1":
        return JSONResponse({"enabled": False})
    if view not in ("suspects", "checked", "pending", "errors", "unmatched", "ambiguous"):
        return JSONResponse(status_code=400, content={"error": "Invalid sound check view"})
    try:
        data = sound_check.load_report()
        confirmed = sound_check.load_confirmed()
        rows = []
        details_available = True
        if view in ("pending", "unmatched", "ambiguous"):
            details = data.get("details")
            if details is None:
                details_available = False
                source = []
            elif not isinstance(details, dict) or not isinstance(details.get(view), list):
                raise ValueError("Invalid sound check details")
            else:
                source = details[view]
                if len(source) != data[view]:
                    raise ValueError("Inconsistent sound check details")
            for entry in source:
                if (not isinstance(entry, dict)
                        or not isinstance(entry.get("artist"), str)
                        or not isinstance(entry.get("title"), str)):
                    raise ValueError("Invalid sound check detail")
                if view == "pending":
                    path = entry.get("path")
                    if not isinstance(path, str) or not path or os.path.isabs(path) or os.path.normpath(path) != path:
                        raise ValueError("Invalid sound check path")
                    rows.append({"artist": entry["artist"], "title": entry["title"], "path": path})
                elif view == "ambiguous":
                    paths = entry.get("paths")
                    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
                        raise ValueError("Invalid sound check paths")
                    rows.append({"artist": entry["artist"], "title": entry["title"], "paths": paths})
                else:
                    rows.append({"artist": entry["artist"], "title": entry["title"]})
        for path, row in data["files"].items() if view in ("suspects", "checked", "errors") else ():
            if (not isinstance(path, str) or not isinstance(row, dict)
                    or not isinstance(row.get("signature"), str)):
                raise ValueError("Invalid sound check row")
            is_error = "error" in row
            is_confirmed = row.get("suspect") and confirmed.get(path) == row.get("signature")
            if (view == "checked" or (view == "errors" and is_error) or
                    (view == "suspects" and (is_error or (row.get("suspect") and not is_confirmed)))):
                if not path or os.path.isabs(path) or os.path.normpath(path) != path:
                    raise ValueError("Invalid sound check path")
                try:
                    library_path = editor._guarded_realpath(os.path.join(config.MUSIC_DIR, path))
                except editor.EditorError as err:
                    raise ValueError("Invalid sound check path") from err
                band = sound_check.peak_band(row) if "error" not in row else "unknown"
                rows.append({"path": path, "artist": row.get("artist", ""),
                             "title": row.get("title", ""), "error": is_error,
                             "suspect": bool(row.get("suspect")), "confirmed": bool(is_confirmed),
                             "signature": row.get("signature", ""), "band": band,
                             "peak_count": row.get("peak_count") if band != "unknown" else None,
                             "library_path": library_path})
        order = {"many": 0, "more": 1, "few": 2, "unknown": 3}
        if view in ("suspects", "checked", "errors"):
            rows.sort(key=lambda row: (order[row["band"]], -(row["peak_count"] or 0)))
        return JSONResponse({"enabled": True, "audio_enabled": config.TAGEDITOR_AUDIO_ENABLED,
                             "generated_at": data["generated_at"], "checked": len(data["files"]),
                             "pending": data["pending"], "errors": data["errors"],
                             "unmatched": data["unmatched"], "ambiguous": data["ambiguous"],
                             "details_available": details_available, "songs": rows})
    except (OSError, ValueError) as err:
        logger.warning("Sound check report unavailable: %s", err)
        return JSONResponse(status_code=503, content={"error": i18n.t("config.ui.missing.sound_unavailable")})


@app.post("/api/sound-check/confirm")
async def api_sound_check_confirm(request: Request, path: str = Form(""), signature: str = Form("")):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    if os.environ.get("UPGRADE_SOUND_CHECK_ENABLED", "0") != "1":
        return JSONResponse(status_code=409, content={"error": i18n.t("config.ui.missing.sound_disabled")})
    try:
        sound_check.confirm(path, signature)
        return JSONResponse({"ok": True})
    except (sound_check.ConfirmationConflict, editor.EditorError) as err:
        logger.warning("Sound check confirmation rejected: %s", err)
        return JSONResponse(status_code=409, content={"error": i18n.t("config.ui.missing.sound_changed")})
    except (OSError, ValueError) as err:
        logger.warning("Could not save sound check confirmation: %s", err)
        return JSONResponse(status_code=503, content={"error": i18n.t("config.ui.missing.sound_unavailable")})


@app.post("/api/missing-songs/mapping")
async def api_missing_mapping(request: Request, artist: str = Form(""), title: str = Form(""),
                              path: str = Form(""), remove: bool = Form(False)):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    try:
        if remove:
            relative = None
        else:
            real = editor._guarded_realpath(path)
            relative = os.path.relpath(real, os.path.realpath(config.MUSIC_DIR))
            if song_mappings.resolve(config.MUSIC_DIR, relative) is None:
                raise ValueError("Invalid library file")
        song_mappings.update(config.ARTIST_DATA_DIR, artist, title, relative)
        return JSONResponse({"ok": True})
    except editor.EditorError as err:
        return _editor_error(err)
    except ValueError as err:
        logger.warning("Invalid song mapping: %s", err)
        return JSONResponse(status_code=400, content={"error": i18n.t("config.ui.missing.invalid")})
    except OSError as err:
        logger.error("Could not save song mapping: %s", err)
        return JSONResponse(status_code=503, content={"error": i18n.t("config.ui.missing.error")})


def _editor_error(err: "editor.EditorError") -> JSONResponse:
    return JSONResponse(status_code=err.status,
                        content={"error": i18n.t(f"config.tageditor.{err.code}")})


@app.get("/api/tageditor/search")
async def api_tageditor_search(request: Request, q: str = "", limit: int = 20):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    return JSONResponse({"ok": True, "results": editor.search(q, limit)})


@app.get("/api/tageditor/missing-metadata")
async def api_tageditor_missing_metadata(request: Request):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    from . import metadata_report
    try:
        return JSONResponse({"ok": True, **metadata_report.load()})
    except (OSError, ValueError) as err:
        logger.warning(i18n.t("config.tageditor.metadata_log_unavailable", error=err))
        return JSONResponse(status_code=503, content={"error": i18n.t("config.tageditor.metadata_unavailable")})


@app.get("/api/tageditor/song")
async def api_tageditor_song(request: Request, path: str = ""):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    try:
        return JSONResponse({"ok": True, "song": editor.load_song(path)})
    except editor.EditorError as err:
        return _editor_error(err)


@app.post("/api/tageditor/save")
async def api_tageditor_save(
    request: Request,
    path: str = Form(""),
    artist: str | None = Form(None),
    title: str | None = Form(None),
    album: str | None = Form(None),
    year: str | None = Form(None),
    track: str | None = Form(None),
    cover_url: str = Form(""),
    cover_file: UploadFile | None = None,
):
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    # The UI submits every tag field (prefilled); the engine decides per field
    # what actually changed. A field absent from the form is not in the dict and
    # is left untouched; a present (even empty) field is passed through so the
    # engine can apply its "empty = leave unchanged" rule.
    submitted: dict = {}
    for name, value in (("artist", artist), ("title", title), ("album", album),
                        ("year", year), ("track", track)):
        if value is not None:
            submitted[name] = value
    data: bytes | None = None
    if cover_file is not None and cover_file.filename:
        # Bounded read: cap at the cover size limit + 1 so an oversize upload is
        # detected (the engine rejects anything over the cap).
        data = await cover_file.read(config.TAGEDITOR_COVER_MAX_BYTES + 1)
    try:
        song = editor.save_song(path, submitted, cover_url=cover_url, cover_file=data)
        return JSONResponse({"ok": True, "song": song})
    except editor.EditorError as err:
        return _editor_error(err)


@app.post("/api/tageditor/move")
async def api_tageditor_move(
    request: Request,
    path: str = Form(""),
    choice: str = Form("cancel"),
    artist: str = Form(""),
    title: str = Form(""),
    album: str = Form(""),
):
    # Second step of the "folder follows the artist tag" dialog (rules 4/5). The
    # tag write was already committed by /api/tageditor/save; this only performs
    # the user's chosen move (into_existing / create_new) or nothing (cancel).
    # The engine never overwrites and degrades a failed move to "not moved".
    if not _current_user(request):
        return JSONResponse(status_code=401, content={"error": i18n.t("config.api.not_authed")})
    try:
        song = editor.move_after_decision(path, choice, artist, title, album)
        return JSONResponse({"ok": True, "song": song})
    except editor.EditorError as err:
        return _editor_error(err)


@app.post("/api/tageditor/convert")
async def api_tageditor_convert(request: Request, path: str = Form("")):
    # FLAC/non-MP3 -> MP3 320 kbps CBR convert. Behind the SAME _current_user
    # auth gate as every other /api/tageditor/* route (401 anon). NOT behind
    # TAGEDITOR_AUDIO_ENABLED: that flag gates only the audio stream/download
    # endpoint; convert is a different capability, gated by auth alone. The path
    # guard + extension allowlist + already-MP3 refusal live in
    # convert.convert_to_mp3 (unit-testable without the HTTP layer).
    if not _current_user(request):
        return JSONResponse(status_code=401,
                            content={"error": i18n.t("config.api.not_authed")})
    try:
        song = convert.convert_to_mp3(path)
        return JSONResponse({"ok": True, "song": song})
    except editor.EditorError as err:
        return _editor_error(err)


@app.post("/api/tageditor/delete")
async def api_tageditor_delete(request: Request, path: str = Form("")):
    # Delete the loaded song REVERSIBLY: move it into MUSIC_DIR/.charts-trash/
    # and clear its manifest entry (so charts-import does not re-import it).
    # Behind the SAME _current_user auth gate (401 anon) as every other
    # /api/tageditor/* route; NOT behind TAGEDITOR_AUDIO_ENABLED (that flag gates
    # only the audio stream/download endpoint). The path guard (realpath inside
    # MUSIC_DIR) + existence check live in editor.delete_song, so a traversal /
    # absolute path outside the library is refused (path_outside) and nothing is
    # moved or removed.
    if not _current_user(request):
        return JSONResponse(status_code=401,
                            content={"error": i18n.t("config.api.not_authed")})
    try:
        result = editor.delete_song(path)
        # The delete moves a new file into the trash via editor.delete_song (it
        # does not go through trash.delete_file), so the TTL-cached trash scan is
        # now stale: without this the freshly trashed row would not appear in the
        # Papierkorb tab until the TTL expired (not even on a page refresh), which
        # also hid its green restore button. Invalidate here so the next trash
        # list re-walks and shows the new tageditor-delete-<date>/ entry.
        trash.invalidate()
        return JSONResponse({"ok": True, **result})
    except editor.EditorError as err:
        return _editor_error(err)


@app.get("/api/tageditor/nonmp3")
async def api_tageditor_nonmp3(request: Request):
    # Read-only list of the non-MP3 AUDIO files in the library (Feature B).
    # Same _current_user auth gate (401 anon); NOT behind TAGEDITOR_AUDIO_ENABLED.
    # Piggybacks on the TTL-cached search index, so it inherits the same pruning
    # (audio-only, @eaDir/#recycle/.charts-trash/dot-folders skipped).
    if not _current_user(request):
        return JSONResponse(status_code=401,
                            content={"error": i18n.t("config.api.not_authed")})
    files, truncated = library.list_nonmp3(config.MUSIC_DIR)
    out = []
    for f in files:
        ext = f["ext"]
        out.append({
            "path": f["path"],
            "rel_path": editor._rel_to_music(f["path"]),
            "ext": ext,
            "format": ext[1:].upper() if ext else "?",
        })
    # Stable, scannable order: sort by the display rel_path, case-insensitive.
    out.sort(key=lambda r: r["rel_path"].lower())
    return JSONResponse({"ok": True, "files": out, "truncated": truncated})


# --- Trash (Papierkorb) manager routes (list / delete / empty) --------------
# All three behind the SAME _current_user auth gate (401 anon) as every other
# /api/tageditor/* route; NOT behind TAGEDITOR_AUDIO_ENABLED (that flag gates
# only the audio stream/download endpoint). The destructive routes resolve the
# path through trash._guarded_trash_realpath, which requires the realpath to sit
# strictly inside MUSIC_DIR/.charts-trash (on top of the UNCHANGED MUSIC_DIR
# guard), so no library file outside the trash can be deleted here.

@app.get("/api/tageditor/trash")
async def api_tageditor_trash(request: Request):
    # Read-only list of the entire MUSIC_DIR/.charts-trash tree with per-file +
    # total size. Fail-open: an absent/unreadable trash yields an empty list.
    if not _current_user(request):
        return JSONResponse(status_code=401,
                            content={"error": i18n.t("config.api.not_authed")})
    scan = trash.scan_trash()
    # Strip the internal absolute 'path' off each entry for the client (the UI
    # only displays rel_path; the absolute path rides in a data-attribute built
    # client-side from the delete route's echo, never leaked in the list body).
    entries = [{"rel_path": e["rel_path"],
                "display_path": e["display_path"], "origin": e["origin"],
                "timestamp": e["timestamp"],
                "ext": e["ext"], "format": e["format"],
                "bytes": e["bytes"], "size_human": e["size_human"],
                "restorable": e["restorable"],
                "path": e["path"]}
               for e in scan["entries"]]
    return JSONResponse({
        "ok": True,
        "entries": entries,
        "total_bytes": scan["total_bytes"],
        "total_human": trash._human_size(scan["total_bytes"]),
        "count": scan["count"],
        "truncated": scan["truncated"],
    })


@app.post("/api/tageditor/trash/delete")
async def api_tageditor_trash_delete(request: Request, path: str = Form("")):
    # Permanently delete ONE trashed file. The trash-root guard + existence check
    # live in trash.delete_file (unit-testable without HTTP); a path outside the
    # trash is refused (path_outside / trash_path_outside) and NEVER deleted.
    if not _current_user(request):
        return JSONResponse(status_code=401,
                            content={"error": i18n.t("config.api.not_authed")})
    try:
        return JSONResponse({"ok": True, **trash.delete_file(path)})
    except editor.EditorError as err:
        return _editor_error(err)


@app.post("/api/tageditor/trash/empty")
async def api_tageditor_trash_empty(request: Request, confirm: str = Form("")):
    # Permanently empty the whole trash. The explicit confirm sentinel ("empty")
    # is enforced server-side in trash.empty_trash (the UI's prominent confirm is
    # defense in depth, not the only gate); without it nothing is removed. Scope
    # is confined to the trash root and symlinks are never followed out.
    if not _current_user(request):
        return JSONResponse(status_code=401,
                            content={"error": i18n.t("config.api.not_authed")})
    try:
        return JSONResponse({"ok": True, **trash.empty_trash(confirm)})
    except editor.EditorError as err:
        return _editor_error(err)


@app.post("/api/tageditor/trash/restore")
async def api_tageditor_trash_restore(request: Request, path: str = Form("")):
    # Restore ONE Tag-Editor-trashed file (reversible, non-destructive) back to
    # its original library location. Behind the SAME _current_user auth gate
    # (401 anon) as every other /api/tageditor/* route; NOT behind
    # TAGEDITOR_AUDIO_ENABLED. trash.restore_file reuses the SAME guards as the
    # trash delete (realpath inside MUSIC_DIR + strictly inside .charts-trash),
    # reads the restore sidecar for the target + manifest entry, REFUSES on a
    # collision (restore_target_exists) and refuses with restore_no_sidecar when
    # there is no restore data (a pre-feature deletion).
    if not _current_user(request):
        return JSONResponse(status_code=401,
                            content={"error": i18n.t("config.api.not_authed")})
    try:
        return JSONResponse({"ok": True, **trash.restore_file(path)})
    except editor.EditorError as err:
        return _editor_error(err)


# Known audio content types for the stream (extension -> MIME). Only these
# extensions may be served; anything else inside MUSIC_DIR is refused. This is
# defense in depth ON TOP of editor._guarded_realpath, not a replacement for it.
_AUDIO_MIME = {
    ".mp3": "audio/mpeg", ".flac": "audio/flac", ".m4a": "audio/mp4",
    ".aac": "audio/aac", ".ogg": "audio/ogg", ".opus": "audio/ogg",
    ".wav": "audio/wav", ".wma": "audio/x-ms-wma", ".aiff": "audio/aiff",
    ".aif": "audio/aiff",
}


@app.get("/api/tageditor/audio")
async def api_tageditor_audio(request: Request, path: str = "", download: int = 0):
    # Gate 1 (auth, FIRST): the identical _current_user check as every other
    # /api/tageditor/* route. An unauthenticated caller gets 401 and never
    # learns whether the feature exists (so the flag state is not probeable).
    if not _current_user(request):
        return JSONResponse(status_code=401,
                            content={"error": i18n.t("config.api.not_authed")})
    # Gate 2 (opt-in flag): fail-closed 403 server-side when the feature is off,
    # regardless of auth. Checked BEFORE any filesystem touch, so when off the
    # endpoint does zero I/O and leaks nothing. An ADDITIONAL gate, not a swap.
    if not config.TAGEDITOR_AUDIO_ENABLED:
        return JSONResponse(status_code=403,
                            content={"error": i18n.t("config.tageditor.audio_disabled")})
    # Gate 3 (path guard + existence + extension): reuse editor._guarded_realpath
    # UNCHANGED (realpath inside MUSIC_DIR), then require an existing regular
    # file with a known audio extension (the allowlist is defense in depth).
    try:
        real = editor._guarded_realpath(path)
    except editor.EditorError as err:
        return _editor_error(err)
    if not os.path.isfile(real):
        return _editor_error(editor.EditorError("not_found", 404))
    ext = os.path.splitext(real)[1].lower()
    if ext not in _AUDIO_MIME:
        return _editor_error(editor.EditorError("bad_audio_ext", 400))
    return audio.stream_file(request, real, _AUDIO_MIME[ext], bool(download))


@app.get("/api/tageditor/cover")
async def api_tageditor_cover(request: Request, path: str = ""):
    # Full-resolution embedded-cover download. Behind the SAME _current_user auth
    # gate (401 anon) as every other /api/tageditor/* route and the SAME
    # editor._guarded_realpath path guard + audio-extension allowlist. It is NOT
    # behind TAGEDITOR_AUDIO_ENABLED: that flag gates only the audio
    # stream/download; cover download is a different capability, gated by auth
    # alone (like convert/list/trash). Unlike the inline preview, this returns
    # the RAW ORIGINAL bytes with NO size cap and NO re-encoding, so even a cover
    # larger than TAGEDITOR_COVER_MAX_BYTES (which only suppresses the preview)
    # downloads in full.
    if not _current_user(request):
        return JSONResponse(status_code=401,
                            content={"error": i18n.t("config.api.not_authed")})
    try:
        data, mime = editor.cover_download(path)
    except editor.EditorError as err:
        return _editor_error(err)
    # Build a sensible download filename from the song tags: "<Artist> - <Title>
    # cover.<ext>", falling back to "cover.<ext>". The extension follows the
    # sniffed mime (png vs jpg). The filename is sanitized (CR/LF/quote/backslash
    # strip + ASCII fallback) via the shared audio helper so the header can never
    # be injected or malformed for a non-ASCII title.
    ext = "png" if mime == "image/png" else "jpg"
    try:
        song = editor.load_song(path)
        artist = (song.get("artist") or "").strip()
        title = (song.get("title") or "").strip()
    except editor.EditorError:
        artist = title = ""
    stem = f"{artist} - {title} cover" if (artist and title) else "cover"
    fname = audio._sanitize_filename(f"{stem}.{ext}")
    headers = {"Content-Disposition": f'attachment; filename="{fname}"'}
    return Response(content=data, media_type=mime, headers=headers)


@app.get("/health")
async def health():
    return {"status": "ok"}


app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")
