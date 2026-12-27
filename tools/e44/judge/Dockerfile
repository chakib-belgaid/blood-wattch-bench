FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    clang lld g++ rustc python3 nodejs libc6-dev && rm -rf /var/lib/apt/lists/*
ARG TARGETARCH
COPY blood-linux.tar.gz /tmp/
RUN case "$TARGETARCH" in \
    arm64) h=668b100fa33ad18a6ecd06977bf758c0c24eccdcdf2ea8f813d37d83c7f483d9 ;; \
    amd64) h=e17a873659d8efbc8b772a50fdfda5d4caa34918f03d69b7bbc519028aceda94 ;; \
    *) exit 1 ;; esac && echo "$h  /tmp/blood-linux.tar.gz" | sha256sum -c - && \
    mkdir /opt/blood && tar -xzf /tmp/blood-linux.tar.gz -C /opt/blood && \
    rm /tmp/blood-linux.tar.gz && chmod -R a+rX /opt/blood
ENV PATH="/opt/blood:$PATH" HOME=/tmp/user XDG_CACHE_HOME=/tmp/cache BLOOD_DB=/tmp/store
WORKDIR /work
USER 65534:65534
RUN blood --version && rustc --version && g++ --version && node --version && python3 --version
