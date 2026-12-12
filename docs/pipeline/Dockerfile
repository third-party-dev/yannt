FROM debian:stable-slim
RUN printf 'Acquire::Retries "5";\nAcquire::http::Timeout "30";\nAcquire::https::Timeout "30";\n' > /etc/apt/apt.conf.d/99net \
    && apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-venv python3-lxml python3-yaml python3-jinja2 \
        python3-markdown-it python3-mdit-py-plugins \
        python3-pygments python3-pathspec global \
        weasyprint poppler-utils python3-pypdf mandoc texinfo epubcheck \
        fonts-liberation fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv --system-site-packages /opt/docpipe-venv \
    && /opt/docpipe-venv/bin/pip install --no-cache-dir griffe==1.15.0
ENV PATH="/opt/docpipe-venv/bin:${PATH}"
WORKDIR /work
ENTRYPOINT ["python3", "/work/engine/build.py"]
