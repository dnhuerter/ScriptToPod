#!/usr/bin/env python3
"""ScriptToPod local service. Python 3 standard library only.

Serves the app, reads recording folders, streams audio with byte ranges,
computes waveform overviews and finds Whisper transcripts. Binds to 127.0.0.1.

    python3 server/scripttopod.py            # http://127.0.0.1:8790
"""
from __future__ import annotations

import array
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import wave
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # the ScriptToPod folder
APP = ROOT / "app" / "index.html"
# The tests point these at a temporary folder, so they never touch real scripts or exports.
DATA = Path(os.environ.get("SCRIPTTOPOD_DATA") or ROOT / "data")  # app state (scripts, markers); not the recordings
CACHE = DATA / "cache"
EXPORTS = Path(os.environ.get("SCRIPTTOPOD_EXPORTS") or ROOT / "exports")  # rough cuts for the audio editor
HOST, PORT = "127.0.0.1", int(os.environ.get("SCRIPTTOPOD_PORT", "8790"))
AUDIO_EXT = {".wav", ".wave", ".mp3", ".m4a", ".aac", ".aif", ".aiff", ".flac", ".ogg", ".opus", ".mp4", ".mov"}
PEAKS = 4000  # overview resolution: points across the whole recording
ID_RE = re.compile(r"^[a-z0-9]{6,40}$")

jobs: dict[str, dict] = {}
jobs_lock = threading.Lock()


# ---------- paths ----------
def roots() -> list[Path]:
    """Folders the app may browse. Default: the user's home. Override in data/config.json."""
    cfg = read_json(DATA / "config.json", {})
    items = cfg.get("roots") or [str(Path.home())]
    return [Path(os.path.expanduser(r)).resolve() for r in items]


def allowed(p: Path) -> bool:
    p = p.resolve()
    ex = ROOT / "examples"  # the example episode always works
    return any(p == r or r in p.parents for r in roots()) or ex in p.parents


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except Exception:
        return default


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), "utf-8")
    os.replace(tmp, path)


def key_for(p: Path) -> str:
    st = p.stat()
    return hashlib.sha1(f"{p.resolve()}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:20]


# ---------- audio ----------
def ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for c in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if os.path.exists(c):
            return c
    # The ffmpeg that ships with imageio-ffmpeg inside the Whisper venv.
    setup = whisper_setup()
    if setup:
        venv = Path(setup["python"]).parent.parent
        for c in sorted(venv.glob("lib/python*/site-packages/imageio_ffmpeg/binaries/ffmpeg*")):
            if c.is_file() and os.access(c, os.X_OK):
                return str(c)
    return None


def wav_info(p: Path) -> dict | None:
    try:
        with wave.open(str(p), "rb") as w:
            return {"rate": w.getframerate(), "channels": w.getnchannels(), "width": w.getsampwidth(), "frames": w.getnframes()}
    except Exception:
        return None


def duration(p: Path) -> float | None:
    info = wav_info(p)
    if info and info["rate"]:
        return info["frames"] / info["rate"]
    ff = ffmpeg()
    if not ff:
        return None
    try:
        out = subprocess.run([ff, "-hide_banner", "-i", str(p)], capture_output=True, text=True, timeout=20).stderr
        m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", out)
        if m:
            return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    except Exception:
        pass
    return None


def peaks(p: Path) -> dict:
    """Max-abs peaks for the overview waveform, cached per file version."""
    cache = CACHE / f"peaks-{key_for(p)}.json"
    hit = read_json(cache, None)
    if hit and hit.get("peaks"):
        return hit
    info = wav_info(p)
    result = {"peaks": [], "duration": duration(p) or 0}
    if info and info["width"] in (2, 3, 4) and info["frames"]:
        result = wav_peaks(p, info)
    elif ffmpeg():
        result = ffmpeg_peaks(p)
    if result.get("peaks"):  # never cache an empty result, ffmpeg may show up later
        write_json(cache, result)
    return result


def wav_peaks(p: Path, info: dict) -> dict:
    """Sparse read: 12 short probes per bucket. Fast even for multi-hour, multi-GB WAVs."""
    frames, ch, width, rate = info["frames"], info["channels"], info["width"], info["rate"]
    n = min(PEAKS, frames)
    per = frames / n
    probe, probes = 400, 12
    out = []
    with wave.open(str(p), "rb") as w:
        for b in range(n):
            lo, m = int(b * per), 0
            step = max(probe, int(per / probes))
            for k in range(probes):
                pos = lo + k * step
                if pos >= min(frames, int((b + 1) * per)):
                    break
                w.setpos(pos)
                m = max(m, peak_of(w.readframes(probe), ch, width))
            out.append(round(min(1.0, m), 3))
    return {"peaks": out, "duration": frames / rate}


def peak_of(raw: bytes, ch: int, width: int) -> float:
    if width == 2:
        a = array.array("h", raw[: len(raw) - len(raw) % 2])
        if sys.byteorder == "big":
            a.byteswap()
        return max((abs(v) for v in a), default=0) / 32768
    if width == 4:
        a = array.array("i", raw[: len(raw) - len(raw) % 4])
        return max((abs(v) for v in a), default=0) / 2147483648
    m = 0
    for i in range(0, len(raw) - 2, 3 * ch):
        m = max(m, abs(int.from_bytes(raw[i : i + 3], "little", signed=True)))
    return m / 8388608


def ffmpeg_peaks(p: Path) -> dict:
    dur = duration(p) or 0
    rate = 400  # downsampled mono is plenty for an overview
    try:
        raw = subprocess.run(
            [ffmpeg(), "-v", "quiet", "-i", str(p), "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
            capture_output=True, timeout=600,
        ).stdout
    except Exception:
        return {"peaks": [], "duration": dur}
    a = array.array("h", raw)
    if sys.byteorder == "big":
        a.byteswap()
    n = len(a)
    if not n:
        return {"peaks": [], "duration": dur}
    per = max(1, n // PEAKS)
    out = [round(max(abs(v) for v in a[i : i + per]) / 32768, 3) for i in range(0, n, per)]
    return {"peaks": out[:PEAKS], "duration": dur or n / rate}


# ---------- transcript search across a folder ----------
_tcache: dict[str, tuple[str, list]] = {}


def search_transcripts(folder: Path, query: str, limit: int = 200) -> dict:
    """Finds a phrase in the spoken text of every transcribed recording below a folder (4 levels deep)."""
    needle = [w for w in re.findall(r"[\w']+", query.lower()) if w]
    out, scanned = [], 0
    if not needle:
        return {"hits": [], "scanned": 0}
    base = len(folder.parts)
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".")) if len(Path(dirpath).parts) - base < 4 else []
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if p.suffix.lower() not in AUDIO_EXT or not transcript_path(p):
                continue
            scanned += 1
            key = key_for(p)
            if _tcache.get(str(p), ("",))[0] != key:
                t = load_transcript(p) or {"words": []}
                _tcache[str(p)] = (key, [(re.sub(r"[^\w']", "", w[0].lower()), w) for w in t["words"]])
            words = _tcache[str(p)][1]
            n = len(needle)
            for i in range(len(words) - n + 1):
                if all(words[i + k][0].startswith(needle[k]) if k == n - 1 else words[i + k][0] == needle[k] for k in range(n)):
                    ctx = " ".join(w[1][0] for w in words[max(0, i - 8): i + n + 8])
                    out.append({"path": str(p), "name": p.name, "t": words[i][1][1], "text": ctx})
                    if len(out) >= limit:
                        return {"hits": out, "scanned": scanned, "more": True}
    return {"hits": out, "scanned": scanned}


# ---------- transcripts ----------
def transcript_path(p: Path) -> Path | None:
    """Whisper JSON next to the recording (same name, or 'name-<suffix>.json'), or our own cache."""
    own = CACHE / f"transcript-{key_for(p)}.json"
    if own.exists():
        return own
    stem = p.stem
    for c in sorted(p.parent.glob(f"{glob_escape(stem)}*.json")):
        if c.name.endswith(".source.json"):
            continue
        rest = c.stem[len(stem):]
        if rest == "" or re.fullmatch(r"-[0-9a-f]{6,64}", rest):
            return c
    return None


def glob_escape(s: str) -> str:
    return re.sub(r"([\[\]*?])", r"[\1]", s)


def load_transcript(p: Path) -> dict | None:
    t = transcript_path(p)
    if not t:
        return None
    raw = read_json(t, None)
    if not raw:
        return None
    words = []
    for seg in raw.get("segments", []):
        spk = seg.get("speaker")
        ws = seg.get("words") or []
        if ws:
            for w in ws:
                if "start" in w and "end" in w:
                    words.append([w.get("word", "").strip(), round(w["start"], 3), round(w["end"], 3), spk])
        elif seg.get("text"):  # no word timings: spread evenly (marked approximate)
            toks = seg["text"].split()
            span = (seg["end"] - seg["start"]) / max(1, len(toks))
            for i, tok in enumerate(toks):
                words.append([tok, round(seg["start"] + i * span, 3), round(seg["start"] + (i + 1) * span, 3), spk])
    return {"language": raw.get("language"), "words": words, "file": t.name}


# ---------- transcription (local Whisper) ----------


def whisper_setup() -> dict | None:
    """A Python with openai-whisper and a models folder. data/config.json may set
    "whisperPython" and "whisperModels"; otherwise ./.venv and ./models (from the setup script).
    Calls the venv's python directly, so a moved venv (stale script shebangs) still works."""
    cfg = read_json(DATA / "config.json", {})
    py = cfg.get("whisperPython")
    models = cfg.get("whisperModels")
    if not py:
        cand = ROOT / ".venv" / "bin" / "python"
        if cand.exists():
            py = str(cand)
    if not models and (ROOT / "models").is_dir():
        models = str(ROOT / "models")
    if not py or not os.path.exists(os.path.expanduser(py)):
        return None
    return {"python": os.path.expanduser(py), "models": os.path.expanduser(models) if models else None, "model": cfg.get("model", "small")}


def whisper_cmd():  # kept for /api/health
    return whisper_setup()


def transcribe(p: Path, job: str) -> None:
    setup = whisper_setup()
    out = CACHE / f"transcript-{key_for(p)}.json"
    log = CACHE / f"transcribe-{key_for(p)}.log"
    try:
        if not setup:
            raise RuntimeError("No local Whisper found")
        cmd = [setup["python"], str(ROOT / "server" / "whisper_worker.py"), str(p), str(out), "--model", setup["model"]]
        if setup["models"]:
            cmd += ["--models-dir", setup["models"]]
        with open(log, "w") as lf:
            proc = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, text=True)
        if proc.returncode or not out.exists():
            lines = [l for l in log.read_text(errors="replace").splitlines() if l.strip()]
            raise RuntimeError((lines[-1] if lines else "Transcription failed")[:400])
        state = {"state": "done"}
    except Exception as e:  # noqa: BLE001
        state = {"state": "error", "error": str(e)}
        print(f"Transcription failed for {p.name}: {e}", flush=True)
    with jobs_lock:
        jobs[job].update(state, finished=time.time())


# ---------- rough cut export (AAF + track WAVs, see export_worker.py) ----------
_export_py: str | None = None


def export_python() -> str:
    """A Python that has pyaaf2: the Whisper venv, ./.venv, or this one. Falls back to the
    first that exists; the worker then writes the WAVs and says that the AAF is missing."""
    global _export_py
    if _export_py:
        return _export_py
    setup = whisper_setup()
    cands = [setup["python"] if setup else None, str(ROOT / ".venv" / "bin" / "python"), sys.executable]
    cands = [c for c in dict.fromkeys(cands) if c and os.path.exists(c)]
    for c in cands:
        try:
            if subprocess.run([c, "-c", "import aaf2"], capture_output=True, timeout=30).returncode == 0:
                _export_py = c
                return c
        except Exception:  # noqa: BLE001
            continue
    return cands[0]


def export_folder(title: str) -> Path:
    name = re.sub(r"\s*:\s*", " - ", title or "Rough cut")
    name = re.sub(r'[\\/*?"<>|\x00-\x1f]+', "-", name).strip(" .")[:80] or "Rough cut"
    base = EXPORTS / f"{name} {time.strftime('%Y-%m-%d %H.%M')}"
    p, n = base, 2
    while p.exists():
        p, n = Path(f"{base} ({n})"), n + 1
    return p


def run_export(plan: dict, job: str) -> None:
    out = Path(plan["out"])
    state: dict = {}
    try:
        out.mkdir(parents=True)
        (out / ".plan.json").write_text(json.dumps(plan, ensure_ascii=False), "utf-8")
        proc = subprocess.Popen([export_python(), str(ROOT / "server" / "export_worker.py"), str(out / ".plan.json")],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        last = ""
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("STEP "):
                with jobs_lock:
                    jobs[job]["step"] = line[5:]
            elif line:
                last = line
        proc.wait()
        res = out / ".result.json"
        if proc.returncode or not res.exists():
            raise RuntimeError((last[6:] if last.startswith("ERROR ") else last) or "Export failed")
        state = {"state": "done", "result": json.loads(res.read_text("utf-8"))}
        res.unlink(missing_ok=True)
        (out / ".plan.json").unlink(missing_ok=True)
    except Exception as e:  # noqa: BLE001
        state = {"state": "error", "error": str(e)}
        print(f"Export failed: {e}", flush=True)
        try:  # leave no half-finished export folder behind
            if out.exists() and not (out / "export.json").exists():
                shutil.rmtree(out)
        except OSError:
            pass
    with jobs_lock:
        jobs[job].update(state, finished=time.time())


# ---------- folder queue: transcribe whole project folders, one file after another ----------
QUEUE = DATA / "queue.json"
queue_lock = threading.Lock()
queue_wake = threading.Event()
queue_now: dict = {}


def queue_state() -> dict:
    q = read_json(QUEUE, None) or {}
    return {"items": q.get("items", []), "errors": q.get("errors", {})}


def audio_files(folder: Path, depth: int = 6):
    base = len(folder.parts)
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".")) if len(Path(dirpath).parts) - base < depth else []
        for name in sorted(filenames):
            if not name.startswith(".") and os.path.splitext(name)[1].lower() in AUDIO_EXT:
                yield Path(dirpath) / name


def queue_add(folder: Path) -> int:
    with queue_lock:
        q = queue_state()
        have = set(q["items"])
        new = [str(p) for p in audio_files(folder) if str(p) not in have and not transcript_path(p)]
        q["items"] += new
        for p in new:
            q["errors"].pop(p, None)
        write_json(QUEUE, q)
    queue_wake.set()
    return len(new)


def queue_cancel(folder: Path) -> None:
    with queue_lock:
        q = queue_state()
        pre = str(folder).rstrip("/") + "/"
        q["items"] = [p for p in q["items"] if not p.startswith(pre)]
        write_json(QUEUE, q)


def queue_status(folder: Path) -> dict:
    pre = str(folder).rstrip("/") + "/"
    files = list(audio_files(folder))
    q = queue_state()
    done = sum(1 for p in files if transcript_path(p))
    cur = queue_now.get("path")
    return {
        "total": len(files),
        "done": done,
        "queued": sum(1 for p in q["items"] if p.startswith(pre)),
        "queuedPaths": [p for p in q["items"] if p.startswith(pre)],
        "errors": {k: v for k, v in q["errors"].items() if k.startswith(pre)},
        "current": queue_now if cur and cur.startswith(pre) else None,
        "busyElsewhere": bool(cur and not cur.startswith(pre)),
    }


def queue_worker() -> None:
    """Works through queue.json in order. Survives restarts; keeps the Mac awake while busy."""
    awake = None
    while True:
        with queue_lock:
            q = queue_state()
            item = q["items"][0] if q["items"] else None
        if not item:
            if awake:
                awake.terminate()
                awake = None
            queue_wake.wait(30)
            queue_wake.clear()
            continue
        if sys.platform == "darwin" and not awake:
            awake = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        p = Path(item)
        if p.is_file() and not transcript_path(p) and whisper_setup():
            job = hashlib.sha1(f"{p}{time.time()}".encode()).hexdigest()[:12]
            with jobs_lock:
                jobs[job] = {"state": "running", "path": str(p), "started": time.time()}
            queue_now.update(path=str(p), name=p.name, started=time.time())
            transcribe(p, job)
            queue_now.clear()
            err = jobs[job].get("error")
        else:
            err = None if p.is_file() else "File not found"
            if not whisper_setup():
                err = "No local Whisper found"
        with queue_lock:
            q = queue_state()
            if item in q["items"]:
                q["items"].remove(item)
            if err:
                q["errors"][item] = err
            write_json(QUEUE, q)
        if err == "No local Whisper found":
            time.sleep(60)


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    server_version = "ScriptToPod/0.2"

    def log_message(self, fmt, *args):  # quiet
        pass

    def guard(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        origin = self.headers.get("Origin")
        if host not in ("127.0.0.1", "localhost") or (origin and not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?$", origin)):
            self.send_error(HTTPStatus.FORBIDDEN)
            return False
        return True

    def send_json(self, value, status=200):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def fail(self, msg, status=400):
        self.send_json({"error": msg}, status)

    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 50 * 1024 * 1024:
            raise ValueError("Request too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def path_param(self, q) -> Path | None:
        raw = (q.get("path") or [""])[0]
        if not raw:
            return None
        p = Path(raw).expanduser().resolve()
        return p if allowed(p) else None

    def do_GET(self):
        if not self.guard():
            return
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html"):
                return self.send_file(APP, "text/html; charset=utf-8")
            if u.path.startswith("/scans/"):
                # replaceable pictures in assets/scans (fixed names, see CREDITS.md)
                name = u.path.rsplit("/", 1)[-1]
                f = ROOT / "assets" / "scans" / name
                if "/" in name or name.startswith(".") or not f.is_file() or f.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                    return self.fail("Not found", 404)
                return self.send_file(f, "image/" + ("jpeg" if f.suffix.lower() in (".jpg", ".jpeg") else f.suffix.lower()[1:]))
            if u.path == "/api/health":
                return self.send_json({"ok": True, "whisper": bool(whisper_cmd()), "ffmpeg": bool(ffmpeg()), "roots": [str(r) for r in roots()], "home": str(ROOT), "exports": str(EXPORTS)})
            if u.path == "/api/state":
                return self.send_json(read_json(DATA / "state.json", None))
            if u.path == "/api/list":
                return self.list_dir(q)
            if u.path == "/api/queue":
                folder = self.path_param(q)
                if not folder or not folder.is_dir():
                    return self.fail("Folder not found", 404)
                return self.send_json(queue_status(folder))
            if u.path == "/api/transcripts":
                folder = self.path_param(q)
                if not folder or not folder.is_dir():
                    return self.fail("Folder not found", 404)
                out = []
                for p in audio_files(folder):
                    t = transcript_path(p)
                    if t:
                        out.append({"path": str(p), "name": p.name, "folder": str(p.parent.relative_to(folder)) if p.parent != folder else "",
                                    "modified": int(t.stat().st_mtime)})
                return self.send_json({"items": out})
            if u.path == "/api/search":
                folder = self.path_param(q)
                if not folder or not folder.is_dir():
                    return self.fail("Folder not found", 404)
                return self.send_json(search_transcripts(folder, (q.get("q") or [""])[0]))
            if u.path == "/api/recording":
                p = self.path_param(q)
                if not p or not p.is_file():
                    return self.fail("Recording not found", 404)
                with jobs_lock:
                    job = next(({"id": k, **j} for k, j in jobs.items() if j.get("path") == str(p) and j["state"] == "running"), None)
                return self.send_json({"path": str(p), "name": p.name, "size": p.stat().st_size, "job": job,
                                       "duration": duration(p), "transcript": load_transcript(p),
                                       "markers": read_json(DATA / "markers" / f"{hashlib.sha1(str(p).encode()).hexdigest()[:20]}.json", [])})
            if u.path == "/api/peaks":
                p = self.path_param(q)
                if not p or not p.is_file():
                    return self.fail("Recording not found", 404)
                return self.send_json(peaks(p))
            if u.path == "/api/audio":
                p = self.path_param(q)
                if not p or not p.is_file():
                    return self.fail("Recording not found", 404)
                return self.send_file(p, mimetypes.guess_type(p.name)[0] or "application/octet-stream", ranges=True)
            if u.path.startswith("/api/jobs/"):
                with jobs_lock:
                    j = jobs.get(u.path.rsplit("/", 1)[1])
                return self.send_json(j or {"state": "unknown"})
            self.send_error(404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # noqa: BLE001
            self.fail(str(e), 500)

    def do_PUT(self):
        if not self.guard():
            return
        u = urllib.parse.urlparse(self.path)
        try:
            if u.path == "/api/state":
                value = self.body_json()
                if not isinstance(value, dict) or not isinstance(value.get("scripts"), list):
                    return self.fail("Invalid state")
                write_json(DATA / "state.json", value)
                self.backup(value)
                return self.send_json({"ok": True, "saved": time.time()})
            if u.path == "/api/markers":
                v = self.body_json()
                p = Path(v.get("path", "")).resolve()
                if not allowed(p):
                    return self.fail("Not allowed", 403)
                write_json(DATA / "markers" / f"{hashlib.sha1(str(p).encode()).hexdigest()[:20]}.json", v.get("markers", []))
                return self.send_json({"ok": True})
            self.send_error(404)
        except Exception as e:  # noqa: BLE001
            self.fail(str(e), 500)

    def do_POST(self):
        if not self.guard():
            return
        u = urllib.parse.urlparse(self.path)
        try:
            if u.path == "/api/queue":
                v = self.body_json()
                folder = Path(v.get("path", "")).resolve()
                if not allowed(folder) or not folder.is_dir():
                    return self.fail("Folder not found", 404)
                if v.get("action") == "cancel":
                    queue_cancel(folder)
                    return self.send_json(queue_status(folder))
                added = queue_add(folder)
                return self.send_json({"added": added, **queue_status(folder)})
            if u.path == "/api/pick-folder":
                # Native "choose folder" dialog on the Mac; folders outside the roots are added to config.
                if sys.platform != "darwin":
                    return self.fail("Folder picker is available on macOS only", 501)
                plain = 'POSIX path of (choose folder with prompt "Choose a folder with recordings")'
                via_events = ('tell application "System Events"\nactivate\n'
                              'set f to choose folder with prompt "Choose a folder with recordings"\n'
                              'end tell\nreturn POSIX path of f')
                r = subprocess.run(["osascript", "-e", plain], capture_output=True, text=True, timeout=600)
                if r.returncode != 0 and "-128" not in r.stderr:
                    print("Folder dialog (plain) failed:", r.stderr.strip(), flush=True)
                    r = subprocess.run(["osascript", "-e", via_events], capture_output=True, text=True, timeout=600)
                if r.returncode != 0:
                    print("Folder dialog failed:", r.stderr.strip(), flush=True)
                    if "-128" in r.stderr:  # cancelled
                        return self.send_json({"path": None})
                    return self.fail("Folder dialog failed: " + (r.stderr.strip() or "unknown error"), 500)
                p = Path(r.stdout.strip()).resolve()
                if not allowed(p):
                    cfg = read_json(DATA / "config.json", {})
                    cfg["roots"] = [*(cfg.get("roots") or [str(Path.home())]), str(p)]
                    write_json(DATA / "config.json", cfg)
                return self.send_json({"path": str(p)})
            if u.path == "/api/export":
                v = self.body_json()
                items = v.get("items") or []
                for it in items:
                    if it.get("type") == "clip":
                        p = Path(it.get("source", "")).resolve()
                        if not allowed(p) or not p.is_file():
                            return self.fail(f"Recording not found: {it.get('name') or p.name}", 404)
                        it["source"] = str(p)
                ff = ffmpeg()
                if not ff:
                    return self.fail("The export needs ffmpeg. Run 'Setup ScriptToPod.command' once.", 409)
                title = str(v.get("title") or "Rough cut")
                plan = {"title": title, "out": str(export_folder(title)), "ffmpeg": ff, "items": items}
                job = hashlib.sha1(f"export{time.time()}".encode()).hexdigest()[:12]
                with jobs_lock:
                    jobs[job] = {"state": "running", "kind": "export", "started": time.time(), "step": "Starting"}
                threading.Thread(target=run_export, args=(plan, job), daemon=True).start()
                return self.send_json({"job": job})
            if u.path == "/api/reveal":
                p = Path(self.body_json().get("path", "")).resolve()
                if not (p == EXPORTS or EXPORTS.resolve() in p.parents) or not p.exists():
                    return self.fail("Not found", 404)
                if sys.platform != "darwin":
                    return self.fail("Show in Finder is available on macOS only", 501)
                subprocess.run(["open", "-R", str(p)], timeout=20)
                return self.send_json({"ok": True})
            if u.path == "/api/transcribe":
                v = self.body_json()
                p = Path(v.get("path", "")).resolve()
                if not allowed(p) or not p.is_file():
                    return self.fail("Recording not found", 404)
                if not whisper_setup():
                    return self.fail("No local Whisper found. Set \"whisperPython\" in data/config.json.", 409)
                with jobs_lock:
                    running = next((k for k, j in jobs.items() if j.get("path") == str(p) and j["state"] == "running"), None)
                if running:
                    return self.send_json({"job": running})
                job = hashlib.sha1(f"{p}{time.time()}".encode()).hexdigest()[:12]
                with jobs_lock:
                    jobs[job] = {"state": "running", "path": str(p), "started": time.time()}
                threading.Thread(target=transcribe, args=(p, job), daemon=True).start()
                return self.send_json({"job": job})
            self.send_error(404)
        except Exception as e:  # noqa: BLE001
            self.fail(str(e), 500)

    # ----- helpers -----
    def backup(self, value):
        """Keep one backup per hour, last 48."""
        d = DATA / "backups"
        name = time.strftime("state-%Y%m%d-%H.json")
        if not (d / name).exists():
            write_json(d / name, value)
            for old in sorted(d.glob("state-*.json"))[:-48]:
                old.unlink(missing_ok=True)

    def list_dir(self, q):
        raw = (q.get("path") or [""])[0]
        if not raw:
            return self.send_json({"path": None, "parent": None, "dirs": [{"name": str(r), "path": str(r)} for r in roots()], "files": []})
        p = Path(raw).expanduser().resolve()
        if not allowed(p) or not p.is_dir():
            return self.fail("Folder not available", 404)
        dirs, files = [], []
        try:
            entries = sorted(os.scandir(p), key=lambda e: e.name.lower())
        except PermissionError:
            return self.fail("No permission for this folder", 403)
        for e in entries:
            if e.name.startswith("."):
                continue
            try:
                if e.is_dir(follow_symlinks=False):
                    dirs.append({"name": e.name, "path": e.path})
                elif os.path.splitext(e.name)[1].lower() in AUDIO_EXT:
                    st = e.stat()
                    fp = Path(e.path)
                    info = wav_info(fp)
                    files.append({
                        "name": e.name, "path": e.path, "size": st.st_size, "modified": st.st_mtime,
                        "duration": (info["frames"] / info["rate"]) if info and info["rate"] else None,
                        "transcript": transcript_path(fp) is not None,
                    })
            except OSError:
                continue
        parent = str(p.parent) if allowed(p.parent) and p not in roots() else None
        self.send_json({"path": str(p), "parent": parent, "dirs": dirs, "files": files})

    def send_file(self, p: Path, ctype: str, ranges=False):
        if not p.exists():
            return self.fail("Build missing: run npm run build" if p == APP else "Not found", 404)
        size = p.stat().st_size
        rng = self.headers.get("Range") if ranges else None
        start, end = 0, size - 1
        m = re.match(r"bytes=(\d*)-(\d*)$", rng or "")
        if m and (m[1] or m[2]):
            if m[1]:
                start = int(m[1])
                end = min(int(m[2]), size - 1) if m[2] else size - 1
            else:
                start = max(0, size - int(m[2]))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        length = end - start + 1
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        if ranges:
            self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with open(p, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    try:
        httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        print(f"ScriptToPod already running? Port {PORT} is busy. Open http://{HOST}:{PORT}/")
        return
    httpd.daemon_threads = True
    threading.Thread(target=queue_worker, daemon=True).start()
    url = f"http://{HOST}:{PORT}/"
    print(f"ScriptToPod running at {url}  (Ctrl+C to stop)")
    if "--no-browser" not in sys.argv and sys.platform == "darwin":
        subprocess.Popen(["open", url])
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
