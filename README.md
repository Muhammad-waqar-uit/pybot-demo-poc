# PyBot Demo POC

This standalone wrapper runs the rule-based
[huggingface/pybot](https://github.com/huggingface/pybot) runtime in a small
local web chat. It is not part of Civiora and does not use a language model.

## Run locally with Docker Compose

```powershell
docker compose up --build -d
docker compose ps
```

Open <http://127.0.0.1:8090>. The Compose setup binds `public/` read-only into
the container, so changes to knowledge files are available on the next question.
To use another local port, set `PYBOT_HOST_PORT` before starting Compose:

```powershell
$env:PYBOT_HOST_PORT = "18090"
docker compose up --build -d
```

Follow logs with `docker compose logs -f pybot`; stop the app with
`docker compose down`.

## Demo interface

The responsive chat page includes an example question, a live count of available
knowledge files, source paths on matched answers, and a clear-chat control.
Questions can be submitted from the keyboard or the Send button.

## Add your own information

Put `.md` or `.txt` files under `public/knowledge/`. The chat searches those
files for relevant passages and returns the matching text with its source path.
It checks the files on every question. The Compose setup mounts the `public`
folder automatically. If running the image directly, mount the folder yourself
(PowerShell):

```powershell
$publicPath = (Resolve-Path .\public).Path
docker run --rm -p 127.0.0.1:8090:8000 --mount "type=bind,source=$publicPath,target=/app/public,readonly" pybot-demo-poc:local
```

Without that mount, Docker uses the bundled copy; rebuild after editing:

```powershell
docker build -t pybot-demo-poc:local .
```

If no passage matches, the app falls back to PyBot's built-in rules. That
fallback is not grounded in your files and may not know the answer. The
knowledge search is local keyword matching, not semantic search or generated
answers. Only add information you are comfortable including in the image.

## GitHub repository metadata

- **Description:** Standalone PyBot demo with a local web chat and keyword-based answers from your own Markdown and text files.
- **Topics:** `pybot`, `python`, `chatbot`, `docker`, `knowledge-base`, `rule-based-chatbot`, `demo`

## Limits

The knowledge lookup is deliberately small and dependency-free: it matches
question keywords to paragraphs, returns up to three excerpts, and labels their
file paths. It does not parse PDFs, use embeddings, or synthesize new answers.
Files are available only to the local app; there is no route that serves the
knowledge directory as static files.
