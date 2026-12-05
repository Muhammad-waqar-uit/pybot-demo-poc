# PyBot (https://github.com/huggingface/pybot) behind a tiny HTTP wrapper.
# Pinned to the commit this wrapper was written against: PyBot has no server of
# its own and no release tags, so a moving `main` would change behaviour silently.
FROM python:3.12-slim

# No dependencies to install: PyBot is pure standard-library Python.
ADD https://github.com/huggingface/pybot/archive/7d63c7fbebb44c7e466e5c8b5c1f341ab767929e.tar.gz /tmp/pybot.tar.gz
RUN mkdir -p /app \
    && tar -xzf /tmp/pybot.tar.gz -C /app --strip-components=1 \
    && rm /tmp/pybot.tar.gz

COPY server.py /app/server.py
COPY public /app/public

WORKDIR /app
ENV PYTHONUNBUFFERED=1
EXPOSE 8000

CMD ["python", "server.py"]
