# Files of real receivers

Read on VU+ receivers (December 2026), used by the tests of the shell clients (`tests/clients/shell/`,
`tests/clients/neutrino/`):

- `ni-vusolo4k/`: NI Neutrino-Image (nightly 2026.12.152, BusyBox 1.38: its `head` has no `-c`, its `sh` has no
  `command` builtin, there is no `sha256sum` but `openssl`): `/proc/bus/nim_sockets` and the version file of the
  image (`image-version`).
- `openpli92-vusolo4k/`: OpenPLi 9.2 (BusyBox 1.33: its `head` has no `-c`; only BusyBox wget, no curl):
  `/proc/bus/nim_sockets`, `/etc/issue` and `/etc/version`.
- `openatv801-vuduo4k/`: OpenATV 8.0.1 on a VU+ Duo4K: `/proc/bus/nim_sockets` (16 sockets "Vuplus DVB-S NIM(45308X
  FBC)", type DVB-S2X: two FBC modules) and the image lines of `/etc/image-version`.
- `openatv801-vuuno4kse/`: OpenATV 8.0.1 on a VU+ Uno4K SE: `/proc/bus/nim_sockets` (8 sockets "Vuplus DVB-S
  NIM(45308X FBC)", type DVB-S2X) and the image lines of `/etc/image-version`.
