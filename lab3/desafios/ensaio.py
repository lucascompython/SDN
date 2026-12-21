import re
import subprocess
import sys
import time
from pathlib import Path

from mininet.net import Mininet
from mininet.node import RemoteController

app, directory = sys.argv[1:]
directory = Path(directory)
net = Mininet(controller=None, build=False, autoSetMacs=True)
switches = ("s1", "s2")


def ovs(command, sw, *args):
    return subprocess.check_output(
        ["ovs-ofctl", "-O", "OpenFlow13", command, sw, *args], universal_newlines=True
    )


def wait_until(check, message):
    for _ in range(80):
        if check():
            return
        time.sleep(0.2)
    raise RuntimeError(message)


def ping(src, dst, allowed=True):
    print(src, "->", dst)
    output = net[src].cmd("LC_ALL=C ping -n -c 2 -i 0.3 -W 1 " + net[dst].IP())
    print(output)
    if not re.search(
        r"2 packets transmitted, %d received," % (2 if allowed else 0), output
    ):
        raise RuntimeError("Resultado inesperado no ping " + src + " -> " + dst)


def acl_test():
    for filename, blocked, allowed in [
        ("original.json", "h2", "h1"),
        ("alternativa.json", "h1", "h2"),
        ("original.json", "h2", "h1"),
    ]:
        print("Política", filename)
        policy = directory / "firewall.json"
        if policy.read_bytes() != (directory / filename).read_bytes():
            # Manter a propriedade do ficheiro do utilizador.
            with policy.open("r+b") as handle:
                handle.write((directory / filename).read_bytes())
                handle.truncate()

        def ready():
            for sw in switches:
                table = ovs("dump-flows", sw, "table=0")
                if (
                    table.count("actions=drop") != 2
                    or "goto_table:1" not in table
                    or "icmp,nw_src=" + net[blocked].IP() not in table
                    or "tp_dst=22" not in table
                ):
                    return False
            return True

        wait_until(ready, "ACL incorreta ou sem recarga")
        ping(blocked, "h4", False)
        ping(allowed, "h4")
        for sw in switches:
            print(sw, ovs("dump-flows", sw, "table=0"))
            print(sw, ovs("dump-flows", sw, "table=1"))


def learning_test():
    loss = net.pingAll(timeout=2)
    time.sleep(0.3)
    for sw in switches:
        table = ovs("dump-flows", sw)
        print(table)
        learned = [
            line for line in table.splitlines() if re.search(r"priority=1[, ]", line)
        ]
        print(sw, "aprendidas=%d" % len(learned))
        if not learned or (
            app == "destino"
            and any(
                "dl_src=" in l or "in_port=" in l or "dl_dst=" not in l for l in learned
            )
        ):
            raise RuntimeError("Verificar critérios de correspondência")
    if loss:
        raise RuntimeError("Perdas no pingall")


def ff_test():
    for sw in switches:
        print(sw, ovs("dump-groups", sw), ovs("dump-flows", sw))
    # Evitar que a resolução ARP interfira na contagem dos dois pings.
    for src, dst in [("h1", "h4"), ("h4", "h1")]:
        net[src].setARP(net[dst].IP(), net[dst].MAC())

    def counts(sw):
        stats = ovs("dump-group-stats", sw)
        buckets = {
            int(i): int(n)
            for i, n in re.findall(r"bucket(\d+):\s*packet_count=(\d+)", stats)
        }
        if set(buckets) != {0, 1}:
            raise RuntimeError("Contadores inesperados em %s: %s" % (sw, stats))
        return (buckets[0], buckets[1])

    def snapshot():
        return {sw: counts(sw) for sw in switches}

    for state, index in [("inicial", 0), ("down", 1), ("up", 0)]:
        print("Principal:", state)
        if state != "inicial":
            for sw in switches:
                subprocess.check_call(["ip", "link", "set", "dev", sw + "-eth3", state])
        # Fazer uma leitura de referência nova depois de cada transição.
        time.sleep(1.5)
        before = snapshot()
        print("Antes:", before)
        ping("h1", "h4")
        # O OVS pode publicar as estatísticas depois de o ping terminar.
        deadline = time.monotonic() + 6
        while True:
            after = snapshot()
            if all(after[s][index] - before[s][index] >= 2 for s in switches):
                break
            if time.monotonic() >= deadline:
                break
            time.sleep(0.25)
        time.sleep(1)
        after = snapshot()
        errors = []
        for sw in switches:
            diff = [x - y for x, y in zip(after[sw], before[sw])]
            print(sw, ovs("dump-group-stats", sw))
            print(sw, "incrementos principal/reserva", diff)
            if diff[index] < 2 or diff[1 - index] != 0:
                errors.append("%s: %s" % (sw, diff))
        if errors:
            raise RuntimeError(
                "Fase %s, bucket esperado %d. %s" % (state, index, ", ".join(errors))
            )


try:
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6653)
    s1, s2 = [
        net.addSwitch(sw, protocols="OpenFlow13", failMode="secure") for sw in switches
    ]
    for i in range(1, 5):
        h = net.addHost("h%d" % i, ip="10.0.0.%d/8" % i, mac="00:00:00:00:00:%02x" % i)
        net.addLink(h, s1 if i < 3 else s2, port1=0, port2=1 + (i - 1) % 2)
    net.addLink(s1, s2, port1=3, port2=3)
    if app == "redundancia":
        net.addLink(s1, s2, port1=4, port2=4)
    net.build()
    net.start()
    marker = "group:10" if app == "redundancia" else "CONTROLLER"
    wait_until(
        lambda: all(marker in ovs("dump-flows", s) for s in switches),
        "Faltam regras iniciais. Consultar o log do Ryu.",
    )
    if app == "acl":
        acl_test()
    elif app == "redundancia":
        ff_test()
    else:
        learning_test()
finally:
    net.stop()
