"""Build the Windows trial ZIP from one committed Git snapshot."""

from __future__ import annotations

import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
RUNTIME = (
    "backend/app",
    "backend/data/questions.json",
    "backend/data/quiz_catalog.json",
    "backend/main.py",
    "backend/requirements.txt",
    "backend/.env.example",
)


def build(commit: str, version: str, destination: Path, npm: str) -> str:
    folder = f"wenjing-408-agent-{version}"
    with TemporaryDirectory(prefix="wenjing-windows-") as temporary:
        workspace = Path(temporary)
        snapshot = workspace / "source.zip"
        subprocess.run(
            [
                "git", "archive", "--format=zip", "-o", str(snapshot), commit, *RUNTIME,
                "frontend", "scripts/windows", "docs/alpha/resource-sources.md",
            ],
            cwd=ROOT,
            check=True,
        )
        source = workspace / "source"
        with ZipFile(snapshot) as archive:
            archive.extractall(source)

        # Keep frontend builds on the same API origin as the packaged backend.
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith("VITE_")}
        env["NPM_CONFIG_REGISTRY"] = "https://registry.npmjs.org"
        env["NPM_CONFIG_REPLACE_REGISTRY_HOST"] = "always"
        frontend = source / "frontend"
        subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=frontend, env=env, check=True)
        subprocess.run([npm, "run", "build"], cwd=frontend, env=env, check=True)

        dist = frontend / "dist"
        if not (dist / "index.html").is_file():
            raise FileNotFoundError("Frontend build did not produce dist/index.html")
        bank = (source / "backend/data/questions.json").read_bytes()
        metadata = {
            "version": version,
            "commit": commit,
            "edition": "workbench-windows",
            "questions": len(json.loads(bank)["questions"]),
            "questionBankSha256": sha256(bank).hexdigest(),
        }
        paths = [
            *(path for path in (source / "backend").rglob("*") if path.is_file()),
            *(path for path in dist.rglob("*") if path.is_file()),
        ]
        staged = workspace / "bundle.zip"
        with ZipFile(staged, mode="w", compression=ZIP_DEFLATED, compresslevel=9) as bundle:
            for path in sorted(paths):
                relative = path.relative_to(source).as_posix()
                bundle.writestr(f"{folder}/{relative}", path.read_bytes())
            for name in ("start-wenjing.cmd", "run-local.py", "README.md"):
                bundle.writestr(f"{folder}/{name}", (source / "scripts/windows" / name).read_bytes())
            bundle.writestr(
                f"{folder}/docs/resource-sources.md",
                (source / "docs/alpha/resource-sources.md").read_bytes(),
            )
            bundle.writestr(f"{folder}/VERSION.json", json.dumps(metadata, indent=2) + "\n")
            bundle.writestr(f"{folder}/backend/.build-commit", commit + "\n")

        with staged.open("rb") as archive:
            digest = file_digest(archive, "sha256").hexdigest()
            archive.seek(0)
            target = destination.open("xb")
            try:
                with target:
                    shutil.copyfileobj(archive, target)
            except OSError:
                destination.unlink()
                raise
        return digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD", help="Git commit, branch or tag to package")
    parser.add_argument("--version", required=True, help="Version or candidate label, e.g. v0.2.0-beta.1")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9][A-Za-z0-9.-]*)?", args.version):
        parser.error("--version must look like v0.2.0-beta.1")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if npm is None:
        parser.error("npm is required. See frontend/package.json for the supported Node.js version.")
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", f"{args.ref}^{{commit}}"],
        cwd=ROOT,
        text=True,
    ).strip()
    directory = args.output_dir.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f"wenjing-408-agent-{args.version}-windows.zip"
    if destination.exists():
        parser.error(f"{destination} already exists")
    digest = build(commit, args.version, destination, npm)
    print(f"Package {destination}")
    print(f"Git commit {commit}")
    print(f"SHA-256 {digest}")


if __name__ == "__main__":
    main()
