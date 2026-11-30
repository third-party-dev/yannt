FROM debian:stable-slim
RUN apt-get update && apt-get install -y --no-install-recommends doxygen graphviz \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /work
ENTRYPOINT ["doxygen"]