FROM python:3.12-slim

# Run as an unprivileged user (UID 1000).
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH
WORKDIR $HOME/app
ENV PYTHONPATH=$HOME/app/src

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user . .

# A large data/ needs an index, and building it needs GEMINI_API_KEY, which must
# never be baked into an image: so it happens at container start.
ENV PORT=7860
EXPOSE 7860

CMD ["sh", "-c", "python scripts/build_index.py && uvicorn ragbot.app:create_default_app --factory --host 0.0.0.0 --port ${PORT}"]
