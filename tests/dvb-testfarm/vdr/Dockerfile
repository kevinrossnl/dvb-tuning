# VDR 2.6.9 of Debian trixie with the shells and downloaders that the VDR client of dvb-tuning can use: dash, BusyBox,
# GNU wget and curl. procps (pidof, pkill) is for the stand-in for systemctl in inside.sh.
FROM debian:trixie-slim
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends vdr vdr-plugin-satip \
      busybox perl wget curl procps ca-certificates \
 && rm -rf /var/lib/apt/lists/*
ENV LANG=C.UTF-8
RUN mkdir -p /srv/vdr/video /var/cache/vdr
ENTRYPOINT []
