# Content Studio — API image
# Build:  docker build -f content_studio/Dockerfile -t content-studio .
# Run:    docker run --env-file .env -p 8080:8080 content-studio
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STUDIO_OUTPUT_DIR=/data/studio_output

# ffmpeg is required for real video/audio composition; fonts cover Arabic + Latin.
RUN apt-get update && apt-get install --no-install-recommends -y \
      ffmpeg \
      fonts-dejavu-core \
      fonts-noto-core \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY content_studio/requirements.txt /app/content_studio/requirements.txt
RUN pip install --no-cache-dir -r /app/content_studio/requirements.txt

COPY content_studio /app/content_studio

VOLUME ["/data"]
EXPOSE 8080

CMD ["uvicorn", "content_studio.api.app:app", "--host", "0.0.0.0", "--port", "8080"]
