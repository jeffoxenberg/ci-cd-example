FROM python:3.12-slim

WORKDIR /app

COPY app.py ./
COPY static ./static

ENV PORT=8080 \
    DATA_DIR=/data

# Run as a non-root user and give it a writable data directory.
RUN useradd --system --uid 10001 app \
    && mkdir -p /data \
    && chown app /data

USER 10001

EXPOSE 8080

CMD ["python", "app.py"]
