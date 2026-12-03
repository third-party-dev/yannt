FROM debian:stable-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
        global universal-ctags python3-pygments python3 \
    && rm -rf /var/lib/apt/lists/*
RUN ln -s /usr/bin/python3 /usr/local/bin/python

# Copy the stock config and extend its skip list so build output, vendored
# and generated trees don't get indexed. Edit EXTRA_SKIP to taste.
ARG EXTRA_SKIP="outputs/,dist/,build/,node_modules/,.git/,.venv/,venv/,__pycache__/,*.egg-info/,*.svg,*.min.map,*.base64.txt"
RUN sed "s#:skip=#:skip=${EXTRA_SKIP},#" /etc/gtags/gtags.conf > /etc/gtags/custom.conf
ENV GTAGSCONF=/etc/gtags/custom.conf
# pygments label = definitions from ctags, references from pygments
ENV GTAGSLABEL=pygments
WORKDIR /src
