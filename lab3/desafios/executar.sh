#!/usr/bin/env bash

set -euo pipefail
cd "$(dirname "$0")"
case "${1:-todos}" in
  todos) apps="acl referencia destino redundancia" ;;
  1) apps=acl ;;
  2) apps="referencia destino" ;;
  3) apps=redundancia ;;
  *) echo "Uso: bash executar.sh [1|2|3|todos]"; exit 2 ;;
esac
for cmd in ryu-manager ovs-ofctl python3 sudo; do command -v "$cmd" >/dev/null; done
sudo -v
sudo python3 -c 'import mininet'
if sudo ovs-vsctl list-br | grep -Eq '^s[12]$'; then
  echo 'Já existe s1 ou s2. Sai do Mininet antes de começar.'; exit 1
fi
python3 -c 'import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("127.0.0.1",6653))'
out=$(mktemp -d "resultados_$(date +%Y%m%d_%H%M%S)_XXXX")
echo "Resultados em $PWD/$out"
cp acl.py referencia.py destino.py redundancia.py original.json alternativa.json "$out/"
cp original.json "$out/firewall.json"
pid=''
stop_ryu() {
  if [[ -n "$pid" ]]; then
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    pid=''
  fi
}
trap stop_ryu EXIT
trap 'exit 130' INT TERM
for app in $apps; do
  echo "=== $app ==="
  ryu-manager --verbose --ofp-tcp-listen-port 6653 "$PWD/$out/$app.py" > "$out/$app.log" 2>&1 &
  pid=$!
  if ! python3 - "$pid" <<'PY'
import os, socket, sys, time
for _ in range(100):
    os.kill(int(sys.argv[1]), 0)
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1',6653)) == 0:
            sys.exit(0)
    time.sleep(.1)
sys.exit(1)
PY
  then tail -40 "$out/$app.log"; exit 1; fi
  sudo python3 -u ensaio.py "$app" "$PWD/$out" 2>&1 | tee "$out/$app.txt"
  stop_ryu
  if grep -E 'Traceback|OFPErrorMsg received|ErrorMsg.*type=' "$out/$app.log"; then
    echo "Verifica $out/$app.log"; exit 1
  fi
done
if [[ -f "$out/destino.txt" ]]; then
  python3 - "$out" <<'PY' | tee "$out/comparacao.txt"
import re,sys,pathlib
for sw in ('s1','s2'):
    a,b=[int(re.search(sw+r' aprendidas=(\d+)', (pathlib.Path(sys.argv[1])/(f+'.txt')).read_text()).group(1)) for f in ('referencia','destino')]
    print('%s: %d -> %d, menos %d (%.1f%%)'%(sw,a,b,a-b,100*(a-b)/a))
PY
fi
echo "Resultados em $PWD/$out"
tar -czf "$out.tar.gz" "$out"
echo "Ficheiro para análise: $PWD/$out.tar.gz"
