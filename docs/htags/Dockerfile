FROM debian:stable-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
        global universal-ctags python3-pygments \
    && rm -rf /var/lib/apt/lists/*
# pygments label = definitions from ctags, references from pygments
ENV GTAGSLABEL=pygments
RUN ln -s /usr/bin/python3 /usr/local/bin/python
WORKDIR /src