# A plain, readable Dockerfile. Not the smallest possible image, not the
# cleverest. You should be able to read every line and say what it does.

# Pinned by digest, Week 9: the tag moves when the image is rebuilt, the digest does not.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# uv installs dependencies fast and is already how we run things locally.
# Pinned, Week 9: `latest` means the build next month is not the build that was tested.
COPY --from=ghcr.io/astral-sh/uv:0.12.23 /uv /usr/local/bin/uv

WORKDIR /app

# Copy the dependency manifests first. Docker caches layers, so dependencies
# only reinstall when these change -- not on every code edit.
COPY pyproject.toml uv.lock ./

# Install from the LOCK, not from pyproject.toml. pyproject says "gradio>=6.0",
# which resolves to whatever is newest on the day you build -- so an image built
# today and one built next month are different applications wearing the same
# tag. The lock pins every package, including the ones you never asked for.
RUN uv export --frozen --no-dev --no-emit-project -o requirements.txt \
 && uv pip install --system --no-cache -r requirements.txt

COPY llm.py app.py schema.py fiberly.py records.py systems.py sample_data.json ./
COPY guardrails/ ./guardrails/
COPY frontend/ ./frontend/

# Don't run as root. Your security review will ask about this.
# UID 10001, the one the Kubernetes manifest runs as.
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 7860

# The records are mounted at run time, never copied in, the same rule as the key:
#   docker run -v <path>/synthetic_sonnet.jsonl:/data/corpus.jsonl:ro ...
ENV CORPUS_PATH=/data/corpus.jsonl
# The Week 7 log is the one thing Fiberly writes, so it goes on a volume (a disk in the cluster), never in the image.
ENV EPISODES_PATH=/log/episodes.db
# Or from the systems themselves, the Week 5 containers, by joining their network:
#   docker run --network databases_default -e FIBERLY_SOURCE=databases -e TRINO_HOST=trino -e TRINO_PORT=8080 \
#     -e PAGESNAP_HOST=mysql -e PAGESNAP_PORT=3306 ...

# The API key is NOT baked into this image. It arrives at runtime via
# environment variable. Never COPY a .env file into a container image --
# anyone who can pull the image can read it.
CMD ["python", "app.py"]
