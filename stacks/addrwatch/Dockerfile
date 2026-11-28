FROM debian:bookworm-slim AS builder

RUN apt-get update && apt-get install -y \
    build-essential \
    autoconf \
    automake \
    git \
    libpcap-dev \
    libevent-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/fln/addrwatch.git /src \
    && cd /src \
    && sh bootstrap.sh \
    && ./configure --prefix=/usr \
    && make \
    && make install DESTDIR=/output

FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y \
    libpcap0.8 \
    libevent-2.1-7 \
    && rm -rf /var/lib/apt/lists/* \
    && echo "addrwatch:x:999:999::/dev/null:/sbin/nologin" >> /etc/passwd \
    && echo "addrwatch:x:999:" >> /etc/group \
    && echo "passwd: files\ngroup: files\nshadow: files" > /etc/nsswitch.conf

COPY --from=builder /output/usr /usr

ENTRYPOINT ["addrwatch"]