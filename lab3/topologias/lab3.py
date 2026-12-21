#!/usr/bin/env python3

from mininet.cli import CLI
from mininet.log import setLogLevel
from mininet.net import Mininet
from mininet.node import RemoteController
from mininet.topo import Topo


class Lab3(Topo):
    def build(self):
        s1 = self.addSwitch("s1", protocols="OpenFlow13")
        s2 = self.addSwitch("s2", protocols="OpenFlow13")
        h1, h2 = self.addHost("h1"), self.addHost("h2")
        h3, h4 = self.addHost("h3"), self.addHost("h4")
        self.addLink(h1, s1, port2=1)
        self.addLink(h2, s1, port2=2)
        self.addLink(h3, s2, port2=1)
        self.addLink(h4, s2, port2=2)
        self.addLink(s1, s2, port1=3, port2=3)


if __name__ == "__main__":
    setLogLevel("info")
    net = Mininet(
        topo=Lab3(),
        controller=RemoteController("c0", ip="127.0.0.1", port=6653),
        autoSetMacs=True,
    )
    net.start()
    CLI(net)
    net.stop()
