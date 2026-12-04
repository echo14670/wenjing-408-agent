"""Serve the trial site's bundled frontend and API on loopback."""

from argparse import ArgumentParser
import os
from pathlib import Path
import sys

from dotenv import load_dotenv
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
import uvicorn


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=4184)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")

    root = Path(__file__).resolve().parent
    backend = root / "backend"
    frontend = root / "frontend/dist"
    if not (frontend / "index.html").is_file():
        parser.error("frontend files are missing; extract the entire release")

    load_dotenv(backend / ".env", override=False)
    os.environ["CORS_ORIGINS"] = f"http://127.0.0.1:{args.port},http://localhost:{args.port}"
    os.environ.setdefault("MODEL_PROFILES_FILE", str(root / ".local/model-profiles.json"))
    os.chdir(backend)
    sys.path.insert(0, str(backend))

    from main import app

    # Accept the same legacy entry URLs as the public site.
    @app.get("/workbench", include_in_schema=False)
    @app.get("/practice", include_in_schema=False)
    def workbench_entry() -> RedirectResponse:
        return RedirectResponse("/#/")

    @app.get("/materials", include_in_schema=False)
    def materials_entry() -> RedirectResponse:
        return RedirectResponse("/#/materials")

    app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    uvicorn.run(app, host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
