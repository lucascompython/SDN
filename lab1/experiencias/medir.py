#!/usr/bin/env python3
import csv
import re
import sys
from pathlib import Path

from mininet.link import TCLink
from mininet.log import setLogLevel
from mininet.net import Mininet

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "topologias"))
from dois_sites import DoisSites

# (largura de banda em Mbit/s, atraso em ms, perda em %)
EXPERIENCIAS = [
    (10, 20, 0),  # Referência
    (1, 20, 0),
    (100, 20, 0),
    (10, 5, 0),
    (10, 50, 0),
    (10, 20, 1),
    (10, 20, 5),
]


def medir_rtt(a1, b1):
    # Aquecer a cache ARP e as regras de encaminhamento
    a1.cmd(f"LC_ALL=C ping -c 3 -W 2 {b1.IP()}")
    saida = a1.cmd(f"LC_ALL=C ping -c 10 -W 2 {b1.IP()}")
    print(saida)

    rtt = re.search(
        r"(?:rtt|round-trip) min/avg/max/\w+ = "
        r"([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)",
        saida,
    )
    perda = re.search(r"([\d.]+)% packet loss", saida)

    # Sem respostas não existe RTT médio deixar a célula vazia
    if perda is None:
        raise RuntimeError("Não foi possível interpretar a saída do ping.")
    if rtt is None and float(perda.group(1)) < 100:
        raise RuntimeError("Não foi possível interpretar o RTT.")
    return (float(rtt.group(2)) if rtt else None, float(perda.group(1)))


def para_mbps(valor):
    # Ex.: '9.42Mbits/sec', '900Kbits/sec', '1.2Gbits/sec'
    numero, unidade = valor.split()
    fatores = {"bits/sec": 1e-6, "Kbits/sec": 1e-3, "Mbits/sec": 1, "Gbits/sec": 1000}
    return round(float(numero) * fatores[unidade], 6)


def medir(bw, delay, loss):
    topo = DoisSites(n=2, bw=bw, delay=f"{delay}ms", loss=loss)
    net = Mininet(topo=topo, link=TCLink)

    try:
        net.start()
        if not net.waitConnected(timeout=10):
            raise RuntimeError("O switch não se ligou ao controlador.")
        a1, b1 = net.get("a1", "b1")

        rtt, perda_ping = medir_rtt(a1, b1)
        servidor, cliente = net.iperf((a1, b1), seconds=10)

        return [
            bw,
            delay,
            loss,
            rtt,
            perda_ping,
            para_mbps(servidor),
            para_mbps(cliente),
        ]
    finally:
        net.stop()


def main():
    setLogLevel("info")
    caminho = Path(__file__).resolve().parent / "resultados.csv"

    with caminho.open("w", newline="", encoding="utf-8") as ficheiro:
        writer = csv.writer(ficheiro)
        writer.writerow(
            [
                "bw_mbps",
                "delay_ms",
                "loss_pct",
                "rtt_medio_ms",
                "perda_ping_pct",
                "iperf_servidor_mbps",
                "iperf_cliente_mbps",
            ]
        )
        for bw, delay, loss in EXPERIENCIAS:
            print(f"\nExperiência: bw={bw} Mbit/s, delay={delay} ms, loss={loss}%")
            resultado = medir(bw, delay, loss)
            writer.writerow(resultado)
            ficheiro.flush()
            print("Resultado:", resultado)

    print(f"\nResultados guardados em {caminho}")


if __name__ == "__main__":
    main()
