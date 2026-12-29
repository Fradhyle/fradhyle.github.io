from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from workers import WorkerEntrypoint, asgi

app = FastAPI(title="Fradhyle Portfolio Worker")

SUPPORTED_LANGS = {"ko", "en"}


def _resolve_locale(request: Request, lang: str | None) -> str:
    if lang in SUPPORTED_LANGS:
        return lang
    cookie_lang = request.cookies.get("lang")
    if cookie_lang in SUPPORTED_LANGS:
        return cookie_lang
    return "ko"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_model=None)
async def root(request: Request, lang: str | None = None) -> Response:
    locale = _resolve_locale(request, lang)
    env = request.scope.get("env")
    assets = getattr(env, "ASSETS", None)

    asset_path = "/index_en.html" if locale == "en" else "/index.html"
    response: Response

    if assets is not None:
        asset_resp = await assets.fetch(f"https://assets.local{asset_path}")
        if asset_resp.status == 404 and asset_path != "/index.html":
            asset_resp = await assets.fetch("https://assets.local/index.html")

        if asset_resp.status == 200:
            html = await asset_resp.text()
            response = HTMLResponse(content=html, status_code=200)
        else:
            response = JSONResponse(
                content={"error": "index.html not found in ASSETS", "path": asset_path},
                status_code=asset_resp.status,
            )
    else:
        response = JSONResponse(content={"service": "portfolio", "lang": locale})

    if lang in SUPPORTED_LANGS:
        response.set_cookie(
            key="lang",
            value=locale,
            max_age=60 * 60 * 24 * 30,
            path="/",
            samesite="lax",
            secure=True,
        )

    response.headers["Vary"] = "Cookie"
    return response


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await asgi.fetch(app, request, self.env)
