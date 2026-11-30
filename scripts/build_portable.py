"""Build the portable Kanga folder for macOS or Linux (Windows: build_portable.ps1).

    python scripts/build_portable.py --out build/Kanga --archive

Run it on the platform you build for (the GitHub workflow uses macos-14 and
ubuntu-22.04). The result has the same layout as the Windows drive:

    Kanga.command | Kanga.sh   launcher (double-click)
    app/runtime/               portable CPython (python-build-standalone)
    app/kanga  app/web  app/assets
    app/bin/llama  app/bin/sd  app/bin/ffmpeg  app/bin/browser
    models/  data/

Needs: the web UI built (web/dist), network access. Nothing is installed on the
build machine outside the output folder and a download cache.
"""

from __future__ import annotations

import argparse
import compileall
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kanga import __version__  # noqa: E402
from kanga.engines.procs import make_runnable, unpack  # noqa: E402

PY_MINOR = "3.12"
LLAMA_BUILD = "b12780"  # same engine build as the Windows drive
DEPENDENCIES = ["fastapi>=0.115", "uvicorn>=0.30", "requests>=2.31", "cryptography>=42", "numpy>=1.26",
                "sherpa-onnx==1.12.40", "pypdf>=4", "playwright==1.65.2"]
MAC = sys.platform == "darwin"
ARM = platform.machine().lower() in {"arm64", "aarch64"}
UA = {"User-Agent": "kanga-build", "Accept": "application/vnd.github+json"}


def step(text: str) -> None:
    print(f"\n==> {text}", flush=True)


def api(url: str):
    headers = dict(UA)
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
        return json.load(response)


def fetch(url: str, target: Path) -> Path:
    if target.is_file() and target.stat().st_size > 0:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "kanga-build"})
            with urllib.request.urlopen(request, timeout=120) as response, open(tmp, "wb") as out:
                shutil.copyfileobj(response, out, 1 << 20)
            tmp.replace(target)
            return target
        except OSError:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return target


def release_asset(repo: str, pattern: str, tag: str = "") -> tuple[str, str, str]:
    """(name, url, tag) of the first asset matching ``pattern``."""
    releases = [api(f"https://api.github.com/repos/{repo}/releases/tags/{tag}")] if tag else \
        api(f"https://api.github.com/repos/{repo}/releases?per_page=10")
    rx = re.compile(pattern)
    for release in releases:
        for asset in release.get("assets", []):
            if rx.search(asset["name"]):
                return asset["name"], asset["browser_download_url"], release["tag_name"]
    raise SystemExit(f"no asset matching {pattern} in {repo}")


def flatten_into(archive: Path, dest: Path) -> None:
    """Unpack and lift a single top-level folder, like the app's own engine installer."""
    staging = dest.with_name(dest.name + ".unpack")
    shutil.rmtree(staging, ignore_errors=True)
    unpack(archive, staging)
    entries = list(staging.iterdir())
    source = entries[0] if len(entries) == 1 and entries[0].is_dir() else staging
    dest.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        shutil.move(str(item), dest / item.name)
    shutil.rmtree(staging, ignore_errors=True)
    make_runnable(dest)


def python_runtime(app: Path, cache: Path) -> Path:
    step(f"Portable Python {PY_MINOR}")
    triple = {(True, True): "aarch64-apple-darwin", (True, False): "x86_64-apple-darwin",
              (False, False): "x86_64-unknown-linux-gnu", (False, True): "aarch64-unknown-linux-gnu"}[(MAC, ARM)]
    name, url, _ = release_asset("astral-sh/python-build-standalone",
                                 rf"^cpython-{re.escape(PY_MINOR)}\.\d+\+\d{{8}}-{triple}-install_only\.tar\.gz$")
    archive = fetch(url, cache / name)
    runtime = app / "runtime"
    shutil.rmtree(runtime, ignore_errors=True)
    with tarfile.open(archive) as bundle:
        bundle.extractall(app, filter="data")  # unpacks to app/python
    (app / "python").rename(runtime)
    python = runtime / "bin" / "python3"
    step("Python dependencies")
    deps = DEPENDENCIES + (["pywebview>=5.0"] if MAC else [])  # Linux opens the default browser instead
    subprocess.run([str(python), "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check", "-q",
                    *deps], check=True)
    return python


def application(app: Path, python: Path) -> None:
    step("Application")
    shutil.copytree(ROOT / "kanga", app / "kanga", ignore=shutil.ignore_patterns("__pycache__"))
    if not (ROOT / "web" / "dist" / "index.html").is_file():
        raise SystemExit("web/dist is missing - run: cd web && npm ci && npm run build")
    shutil.copytree(ROOT / "web" / "dist", app / "web" / "dist")
    shutil.copytree(ROOT / "assets", app / "assets")
    compileall.compile_dir(str(app / "kanga"), quiet=1)


def engines(app: Path, cache: Path) -> None:
    arch = "arm64" if ARM else "x64"
    step(f"llama.cpp {LLAMA_BUILD}")
    pattern = rf"-bin-macos-{arch}\.(zip|tar\.gz)$" if MAC else rf"-bin-ubuntu-vulkan-{arch}\.(zip|tar\.gz)$"
    name, url, tag = release_asset("ggml-org/llama.cpp", pattern, LLAMA_BUILD)
    flatten_into(fetch(url, cache / name), app / "bin" / "llama")
    (app / "bin" / "llama" / "BUILD").write_text(tag, "utf-8")

    step("stable-diffusion.cpp")
    pattern = r"bin-Darwin-macOS-[\d.]+-arm64\.zip$" if MAC else r"bin-Linux-Ubuntu-[\d.]+-x86_64-vulkan\.zip$"
    name, url, tag = release_asset("leejet/stable-diffusion.cpp", pattern)
    flatten_into(fetch(url, cache / name), app / "bin" / "sd")
    (app / "bin" / "sd" / "BUILD").write_text(tag, "utf-8")

    step("ffmpeg")
    target = app / "bin" / "ffmpeg"
    target.mkdir(parents=True, exist_ok=True)
    try:
        if MAC:
            # static macOS builds: osxexperts (Apple Silicon) / evermeet (Intel); the page names the current zip
            if ARM:
                with urllib.request.urlopen(urllib.request.Request(
                        "https://www.osxexperts.net/", headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as page:
                    links = re.findall(r'href="([^"]*ffmpeg\d+arm\.zip)"', page.read().decode("utf-8", "replace"))
                if not links:
                    raise OSError("no arm64 ffmpeg link found")
                url = links[0] if links[0].startswith("http") else "https://www.osxexperts.net/" + links[0].lstrip("/")
            else:
                url = api("https://evermeet.cx/ffmpeg/info/ffmpeg/release")["download"]["zip"]["url"]
            archive = fetch(url, cache / Path(url).name)
            with zipfile.ZipFile(archive) as bundle:
                member = next(n for n in bundle.namelist() if Path(n).name == "ffmpeg")
                (target / "ffmpeg").write_bytes(bundle.read(member))
        else:
            url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz"
            archive = fetch(url, cache / "ffmpeg-linux64-gpl.tar.xz")
            with tarfile.open(archive) as bundle:
                for member in bundle.getmembers():
                    if member.name.endswith("/bin/ffmpeg") or member.name.endswith("/LICENSE.txt"):
                        data = bundle.extractfile(member)
                        if data:
                            (target / Path(member.name).name).write_bytes(data.read())
        make_runnable(target)
    except (OSError, StopIteration, KeyError) as exc:
        # the video studio then uses an installed ffmpeg (brew install ffmpeg / apt install ffmpeg)
        print(f"    ffmpeg not bundled: {exc}")

    step("Browser (Chromium)")
    env = {**os.environ, "PLAYWRIGHT_BROWSERS_PATH": str(app / "bin" / "browser")}
    subprocess.run([str(app / "runtime" / "bin" / "python3"), "-m", "playwright", "install", "--no-shell",
                    "chromium"], check=True, env=env)


def launcher(out: Path) -> None:
    step("Launcher and folders")
    for folder in ("models/llm", "models/voice", "models/stt", "models/image/diffusion_models",
                   "models/image/checkpoints", "models/image/text_encoders", "models/image/vae",
                   "models/image/loras", "data"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    name = "Kanga.command" if MAC else "Kanga.sh"
    shutil.copy(ROOT / "launcher" / "Kanga.sh", out / name)
    (out / name).chmod(0o755)
    shutil.copy(ROOT / "LICENSE", out / "LICENSE.txt")
    shutil.copy(ROOT / "docs" / "README-drive.txt", out / "README.txt")


def smoke_test(out: Path) -> None:
    step("Smoke test")
    python = out / "app" / "runtime" / "bin" / "python3"
    env = {**os.environ, "KANGA_ROOT": str(out), "PYTHONPATH": str(out / "app"), "PYTHONNOUSERSITE": "1"}
    code = ("import os, kanga.api, sherpa_onnx, playwright.sync_api\n"
            "from kanga import paths, video, browser\n"
            "from kanga.engines import llm, image\n"
            "assert paths.ROOT.samefile(os.environ['KANGA_ROOT']), paths.ROOT\n"
            "assert paths.WEB_DIR.is_dir(), 'web ui missing'\n"
            "assert llm.binary(), 'llama-server missing'\n"
            "assert image.binary(), 'sd-server missing'\n"
            "assert browser.available(), 'chromium missing'\n"
            "print('ok', paths.ROOT, 'ffmpeg:', video.available())\n")
    subprocess.run([str(python), "-c", code], check=True, env=env, cwd=out)
    # the engine binaries really start (catches a missing library or a wrong architecture)
    for binary in (out / "app" / "bin" / "llama").rglob("llama-server"):
        result = subprocess.run([str(binary), "--version"], capture_output=True, text=True, timeout=60)
        print("    llama-server:", (result.stdout + result.stderr).strip().splitlines()[-1:])
        break
    # the server answers
    server = subprocess.Popen([str(python), "-m", "kanga", "serve", "--no-browser", "--port", "8399"], env=env, cwd=out)
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen("http://127.0.0.1:8399/api/health", timeout=2) as response:
                    print("    health:", response.read().decode()[:120])
                    break
            except OSError:
                time.sleep(1)
        else:
            raise SystemExit("the server did not answer")
    finally:
        server.terminate()
        server.wait(20)
    shutil.rmtree(out / "data", ignore_errors=True)
    (out / "data").mkdir()


def archive(out: Path) -> Path:
    step("Archive")
    system = "macos" if MAC else "linux"
    arch = "arm64" if ARM else "x64"
    if MAC:  # ditto keeps permissions and is what Finder's "Compress" uses
        target = out.parent / f"Kanga-{__version__}-portable-{system}-{arch}.zip"
        target.unlink(missing_ok=True)
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(out), str(target)], check=True)
    else:
        target = out.parent / f"Kanga-{__version__}-portable-{system}-{arch}.tar.gz"
        with tarfile.open(target, "w:gz") as bundle:
            bundle.add(out, arcname="Kanga")
    print("   ", target, round(target.stat().st_size / 1024 ** 2), "MB")
    return target


def main() -> None:
    if os.name == "nt":
        raise SystemExit("On Windows use scripts/build_portable.ps1")
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "build" / "Kanga"))
    parser.add_argument("--cache", default=str(ROOT / "build" / "cache"))
    parser.add_argument("--archive", action="store_true")
    args = parser.parse_args()
    out, cache = Path(args.out).resolve(), Path(args.cache).resolve()
    step(f"Kanga {__version__} -> {out}")
    shutil.rmtree(out, ignore_errors=True)
    app = out / "app"
    app.mkdir(parents=True)
    python = python_runtime(app, cache)
    application(app, python)
    engines(app, cache)
    launcher(out)
    smoke_test(out)
    if args.archive:
        archive(out)


if __name__ == "__main__":
    main()
