"""Local web chat for PyBot with keyword search over user-provided text files.

Matching passages are returned with their file paths. Questions without a
match use PyBot's built-in rule-based runtime. No model or extra packages.

    GET  /        chat page
    POST /ask     {"message": "..."} -> {"reply", "sources", "module", "ms"}
    POST /reset   forget the conversation
    GET  /health  readiness probe
"""

import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "0.0.0.0"
PORT = 8000
MAX_MESSAGE_CHARS = 2000
KNOWLEDGE_DIR = Path(__file__).resolve().parent / "public" / "knowledge"
KNOWLEDGE_SUFFIXES = {".md", ".txt"}
STOP_WORDS = {
    "about", "after", "all", "and", "are", "can", "does", "for", "from",
    "have", "how", "into", "is", "it", "its", "of", "on", "our", "the",
    "their", "this", "to", "was", "what", "when", "where", "which", "who",
    "why", "with", "you", "your",
}

# PyBot keeps conversation state in a dict per conversation. This service is a
# single-user comparison toy, so one shared memory is enough; the lock keeps
# concurrent requests from interleaving turns.
_memory: dict = {}
_lock = threading.Lock()
_runtime = None


def runtime():
    """Import PyBot's runtime once (compiling 640k lines is slow)."""
    global _runtime
    if _runtime is None:
        from bot import runtime as bot_runtime

        _runtime = bot_runtime
    return _runtime


def knowledge_chunks(text: str) -> list[str]:
    chunks = []
    heading = []
    paragraph = []

    def flush() -> None:
        if heading or paragraph:
            chunks.append(" ".join(heading + paragraph))
            heading.clear()
            paragraph.clear()

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if paragraph:
                flush()
            continue
        if stripped.startswith("#") and not paragraph:
            heading.append(stripped.lstrip("#").strip())
        else:
            paragraph.append(stripped)
    flush()
    return chunks


def knowledge_terms(text: str) -> set[str]:
    return {
        term
        for term in re.findall(r"\w+", text.casefold(), flags=re.UNICODE)
        if len(term) > 1 and term not in STOP_WORDS
    }


def search_knowledge(question: str, knowledge_dir: Path = KNOWLEDGE_DIR) -> list[dict]:
    query_terms = knowledge_terms(question)
    if not query_terms or not knowledge_dir.is_dir():
        return []

    matches = []
    for path in sorted(knowledge_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in KNOWLEDGE_SUFFIXES:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            print("[knowledge] could not read %s: %s" % (path, error), flush=True)
            continue

        for chunk in knowledge_chunks(content):
            overlap = query_terms.intersection(knowledge_terms(chunk))
            score = len(overlap) / len(query_terms)
            if score < 0.34:
                continue
            matches.append({
                "score": score,
                "overlap": len(overlap),
                "source": str(path.relative_to(knowledge_dir.parent)).replace("\\", "/"),
                "text": chunk[:1200],
            })

    matches.sort(key=lambda item: (item["score"], item["overlap"]), reverse=True)
    return matches[:3]


def knowledge_file_count(knowledge_dir: Path = KNOWLEDGE_DIR) -> int:
    if not knowledge_dir.is_dir():
        return 0
    return sum(
        1
        for path in knowledge_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in KNOWLEDGE_SUFFIXES
    )


def ask(text: str, knowledge_dir: Path = KNOWLEDGE_DIR) -> dict:
    started = time.perf_counter()
    matches = search_knowledge(text, knowledge_dir)
    if matches:
        reply = "I found these relevant passages in the local knowledge files:\n\n"
        reply += "\n\n".join("- %s\nSource: %s" % (item["text"], item["source"]) for item in matches)
        return {
            "reply": reply,
            "module": "local knowledge",
            "sources": [item["source"] for item in matches],
            "knowledge_found": True,
            "ms": int((time.perf_counter() - started) * 1000),
        }

    try:
        with _lock:
            result = runtime().turn(text, _memory)
        reply = " ".join(str(result.get("reply", "")).split()) or "Hello!"
        module = result.get("module")
    except Exception as error:  # noqa: BLE001 - always answer, like PyBot's own CLI
        reply = "PyBot could not answer that: %s" % error
        module = None
    return {
        "reply": reply,
        "module": module,
        "sources": [],
        "knowledge_found": False,
        "ms": int((time.perf_counter() - started) * 1000),
    }


PAGE = (Path(__file__).resolve().parent / "public" / "index.html").read_text(encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "PyBotHTTP/1.0"

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

    def do_GET(self) -> None:  # noqa: N802 - http.server naming
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/health":
            self._json(200, {
                "ok": True,
                "bot": "pybot",
                "knowledge_files": knowledge_file_count(),
            })
        else:
            self._json(404, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802 - http.server naming
        if self.path == "/reset":
            with _lock:
                _memory.clear()
            self._json(200, {"ok": True})
            return
        if self.path != "/ask":
            self._json(404, {"error": "Not found"})
            return

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(length, 64 * 1024))
        try:
            payload = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "Body must be JSON"})
            return
        message = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(message, str) or not message.strip():
            self._json(400, {"error": "Send {\"message\": \"...\"}"})
            return
        self._json(200, ask(message.strip()[:MAX_MESSAGE_CHARS]))

    def log_message(self, fmt: str, *args) -> None:
        # Keep the container log to one line per request, without timestamps noise.
        print("[pybot] " + (fmt % args), flush=True)


def main() -> None:
    print("[pybot] loading runtime (compiling ~640k lines takes a few seconds)...", flush=True)
    started = time.perf_counter()
    runtime()
    print("[pybot] ready in %.1fs; listening on %s:%s" % (time.perf_counter() - started, HOST, PORT), flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
