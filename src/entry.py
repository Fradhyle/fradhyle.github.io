from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from workers import WorkerEntrypoint, asgi

app = FastAPI(title="Fradhyle Portfolio Worker")

SUPPORTED_LANGS = {"ko", "en"}


def _resolve_locale(
    request: Request, lang: str | None, default_lang: str = "ko"
) -> str:
    if lang in SUPPORTED_LANGS:
        return lang
    cookie_lang = request.cookies.get("lang")
    if cookie_lang in SUPPORTED_LANGS:
        return cookie_lang
    return default_lang


def _apply_lang_headers(
    response: Response, locale: str, persist_cookie: bool
) -> Response:
    if persist_cookie:
        response.set_cookie(
            key="lang",
            value=locale,
            max_age=60 * 60 * 24 * 30,
            path="/",
            samesite="lax",
            secure=True,
        )
    response.headers["Cache-Control"] = "private, no-cache"
    response.headers["Vary"] = "Cookie"
    return response


async def _serve_html_asset(
    request: Request,
    asset_path: str,
    locale: str,
    persist_cookie: bool,
    fallback_path: str = "/index.html",
) -> Response:
    env = request.scope.get("env")
    assets = getattr(env, "ASSETS", None)

    if assets is None:
        response = JSONResponse(content={"service": "portfolio", "lang": locale})
        return _apply_lang_headers(response, locale, persist_cookie)

    asset_resp = await assets.fetch(f"https://assets.local{asset_path}")
    if asset_resp.status == 404 and asset_path != fallback_path:
        asset_resp = await assets.fetch(f"https://assets.local{fallback_path}")

    if asset_resp.status == 200:
        html = await asset_resp.text()
        response = HTMLResponse(content=html, status_code=200)
    else:
        response = JSONResponse(
            content={"error": "HTML asset not found in ASSETS", "path": asset_path},
            status_code=asset_resp.status,
        )

    return _apply_lang_headers(response, locale, persist_cookie)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_model=None)
async def root(request: Request, lang: str | None = None) -> Response:
    locale = _resolve_locale(request, lang)
    asset_path = "/index_en.html" if locale == "en" else "/index.html"
    return await _serve_html_asset(
        request=request,
        asset_path=asset_path,
        locale=locale,
        persist_cookie=lang in SUPPORTED_LANGS,
    )


@app.get("/index.html", response_model=None)
async def index_ko(request: Request) -> Response:
    return await _serve_html_asset(
        request=request,
        asset_path="/index.html",
        locale="ko",
        persist_cookie=True,
    )


@app.get("/index_en.html", response_model=None)
async def index_en(request: Request) -> Response:
    return await _serve_html_asset(
        request=request,
        asset_path="/index_en.html",
        locale="en",
        persist_cookie=True,
    )


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await asgi.fetch(app, request, self.env)
