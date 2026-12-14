import shutil
import subprocess as sp
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
VIP = "10.0.0.100"
H3 = "10.0.0.3"


def executar(net):
    h1, h2, h3 = [net[n] for n in ("h1", "h2", "h3")]
    for name in ("ovs-ofctl", "ping", "tcpdump", "curl", "ip", "ss", "timeout"):
        if not shutil.which(name):
            raise RuntimeError("Falta instalar " + name)
    for i in range(1, 5):
        h = net["h%d" % i]
        if h.IP() != "10.0.0.%d" % i or h.MAC() != "00:00:00:00:00:0%d" % i:
            raise RuntimeError("Confirma a topologia e os MACs do Lab 2.")
    for sw, peers in [("s1", ["h1", "h2", "s2"]), ("s2", ["h3", "h4", "s1"])]:
        for port, peer in enumerate(peers, 1):
            link = net[sw].intfs[port].link
            if peer not in (link.intf1.node.name, link.intf2.node.name):
                raise RuntimeError("Porta inesperada em " + sw)
    out = BASE / "desafios" / "resultados"
    out.mkdir()
    print("Resultados em", out)

    def log(s):
        print(s)
        with (out / ("nivel%d.txt" % nivel)).open("a") as f:
            print(s, file=f)

    def run(host, args, allowed=(0,)):
        log((host.name if host else "sh") + " " + " ".join(args))
        p = (host.popen if host else sp.Popen)(args, stdout=sp.PIPE, stderr=sp.STDOUT)
        data = p.communicate()[0].decode(errors="replace")
        log(data.rstrip())
        if p.returncode not in allowed:
            raise RuntimeError("Falhou " + args[0])
        return data

    def ovs(*args):
        return run(None, ["ovs-ofctl", "-O", "OpenFlow13"] + list(args))

    def instalar():
        ovs("del-flows", "s1")
        ovs("add-flows", "s1", str(BASE / "regras" / ("n%d_s1.flows" % nivel)))

    nivel = 1
    ovs("del-flows", "s2")
    ovs("add-flows", "s2", str(BASE / "regras/desafios_s2.flows"))
    for intervalo in ("2", "7"):
        instalar()
        run(h1, ["ping", "-n", "-i", intervalo, "-c", "3", "-W", "1", H3], (0, 1))
        ovs("dump-flows", "s1")

    nivel = 2
    instalar()
    cap = str(out / "ids.pcap")
    filtro = "icmp and src host 10.0.0.1 and dst host 10.0.0.3"
    args = [
        "timeout",
        "10",
        "tcpdump",
        "-i",
        "h2-eth0",
        "-U",
        "-c",
        "3",
        "-w",
        "-",
        filtro,
    ]
    log("h2 " + " ".join(args) + " > " + cap)
    with open(cap, "wb") as stream:
        proc = h2.popen(args, stdout=stream, stderr=sp.PIPE)
    time.sleep(1)
    run(h1, ["ping", "-n", "-c", "3", "-W", "1", H3], (0, 1))
    log(proc.communicate()[1].decode(errors="replace"))
    ovs("dump-flows", "s1")
    if Path(cap).stat().st_size:
        run(h2, ["tcpdump", "-nn", "-e", "-r", cap], (0, 1))

    nivel = 3
    instalar()
    dev = "h1-eth0"
    if run(h1, ["ip", "neigh", "show", VIP, "dev", dev]).strip():
        raise RuntimeError(
            "Já existe uma entrada para o VIP. Confirma-a antes de a remover."
        )
    server = None
    with tempfile.TemporaryDirectory() as tmp:
        try:
            if not run(h3, ["ss", "-Hltn", "sport = :80"]).strip():
                Path(tmp, "index.html").write_text("Resposta HTTP de h3\n")
                server = h3.popen(
                    ["python3", "-m", "http.server", "80"],
                    cwd=tmp,
                    stdout=sp.DEVNULL,
                    stderr=sp.DEVNULL,
                )
                time.sleep(1)
                if server.poll() is not None:
                    raise RuntimeError("Erro a iniciar HTTP em h3.")
            run(
                h1,
                [
                    "ip",
                    "neigh",
                    "add",
                    VIP,
                    "lladdr",
                    "00:00:00:00:00:64",
                    "nud",
                    "permanent",
                    "dev",
                    dev,
                ],
            )
            try:
                run(h1, ["ip", "neigh", "show", VIP, "dev", dev])
                run(
                    h1,
                    [
                        "curl",
                        "--noproxy",
                        "*",
                        "-fsSi",
                        "--max-time",
                        "5",
                        "http://" + VIP + "/",
                    ],
                )
                time.sleep(1)
                ovs("dump-flows", "s1")
            finally:
                run(h1, ["ip", "neigh", "del", VIP, "dev", dev])
        finally:
            if server is not None:
                server.terminate()
                server.wait()
    print("Fim dos testes. Consulta", out)
