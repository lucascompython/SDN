import json
from ipaddress import IPv4Address
from pathlib import Path

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import (
    CONFIG_DISPATCHER,
    DEAD_DISPATCHER,
    MAIN_DISPATCHER,
    set_ev_cls,
)
from ryu.lib import hub
from ryu.lib.packet import ether_types, ethernet, packet
from ryu.ofproto import ofproto_v1_3

POLICY = Path(__file__).resolve().with_name("firewall.json")
PROTO = {"icmp": 1, "tcp": 6, "udp": 17}


class Firewall(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mac_to_port = {}
        self.switches = {}
        self.cookie = 0xAC100001
        self.raw = POLICY.read_bytes()
        self.rules = self.parse(self.raw)
        self.logger.info(
            "ACL inicial cookie=%#x regras=%d", self.cookie, len(self.rules)
        )
        self.threads.append(hub.spawn(self.watch))

    def parse(self, raw):
        rules = json.loads(raw)
        if not isinstance(rules, list):
            raise ValueError("A política deve ser uma lista")
        result = []
        for r in rules:
            if not isinstance(r, dict) or set(r) - {
                "proto",
                "src",
                "dst",
                "dst_port",
                "action",
            }:
                raise ValueError("Campos inválidos")
            for key in ("src", "dst"):
                if not isinstance(r[key], str):
                    raise ValueError("Endereço IPv4 inválido")
                IPv4Address(r[key])
            result.append(self.match_fields(r))
        return result

    @set_ev_cls(ofp_event.EventOFPStateChange, DEAD_DISPATCHER)
    def disconnected(self, ev):
        dp = ev.datapath
        if self.switches.get(dp.id) is dp:
            self.switches.pop(dp.id)

    def watch(self):
        while True:
            hub.sleep(1)
            try:
                raw = POLICY.read_bytes()
                if raw == self.raw:
                    continue
                rules = self.parse(raw)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.logger.warning("ACL mantida, JSON inválido: %s", exc)
                continue
            self.raw, self.rules = raw, rules
            self.cookie = 0xAC100002 if self.cookie == 0xAC100001 else 0xAC100001
            for dp in list(self.switches.values()):
                self.install_acl(dp)
            self.logger.info(
                "ACL atualizada cookie=%#x regras=%d", self.cookie, len(rules)
            )

    @staticmethod
    def match_fields(rule):
        proto = rule["proto"]
        if rule["action"] != "deny" or proto not in PROTO:
            raise ValueError("Regra não suportada: %s" % rule)
        fields = dict(
            eth_type=0x0800,
            ip_proto=PROTO[proto],
            ipv4_src=rule["src"],
            ipv4_dst=rule["dst"],
        )
        if "dst_port" in rule:
            port = rule["dst_port"]
            if proto == "icmp" or type(port) is not int or not 0 <= port <= 65535:
                raise ValueError("Porta inválida: %s" % rule)
            fields[proto + "_dst"] = port
        return fields

    def install_acl(self, dp):
        parser = dp.ofproto_parser
        # Sem instruções, o processamento termina aqui e a trama é descartada.
        for fields in self.rules:
            dp.send_msg(
                parser.OFPFlowMod(
                    datapath=dp,
                    table_id=0,
                    priority=100,
                    cookie=self.cookie,
                    match=parser.OFPMatch(**fields),
                    instructions=[],
                )
            )
        # Só remover a geração anterior depois de processar os novos bloqueios.
        ofp = dp.ofproto
        dp.send_msg(parser.OFPBarrierRequest(dp))
        previous = 0xAC100002 if self.cookie == 0xAC100001 else 0xAC100001
        dp.send_msg(
            parser.OFPFlowMod(
                datapath=dp,
                table_id=0,
                command=ofp.OFPFC_DELETE,
                cookie=previous,
                cookie_mask=0xFFFFFFFFFFFFFFFF,
                out_port=ofp.OFPP_ANY,
                out_group=ofp.OFPG_ANY,
                match=parser.OFPMatch(),
            )
        )
        dp.send_msg(parser.OFPBarrierRequest(dp))

    def install_default(self, dp):
        parser = dp.ofproto_parser
        dp.send_msg(
            parser.OFPFlowMod(
                datapath=dp,
                table_id=0,
                priority=0,
                match=parser.OFPMatch(),
                instructions=[parser.OFPInstructionGotoTable(1)],
            )
        )

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        dp = ev.msg.datapath
        ofp, parser = dp.ofproto, dp.ofproto_parser
        self.mac_to_port[dp.id] = {}

        self.switches[dp.id] = dp
        self.install_acl(dp)
        self.install_default(dp)

        # A table-miss permanece ativa mesmo quando as regras aprendidas expiram.
        controller = parser.OFPActionOutput(ofp.OFPP_CONTROLLER, ofp.OFPCML_NO_BUFFER)
        self.add_flow(dp, 0, parser.OFPMatch(), [controller], table_id=1)
        self.logger.info(
            "[ACL] dpid=%s ACL enviada (tabela 0), table-miss enviada (tabela 1)", dp.id
        )

    def add_flow(self, dp, priority, match, actions, idle=0, table_id=0):
        ofp, parser = dp.ofproto, dp.ofproto_parser
        inst = [parser.OFPInstructionActions(ofp.OFPIT_APPLY_ACTIONS, actions)]
        flow = parser.OFPFlowMod(
            datapath=dp,
            table_id=table_id,
            priority=priority,
            match=match,
            instructions=inst,
            idle_timeout=idle,
        )
        dp.send_msg(flow)

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        msg = ev.msg
        dp = msg.datapath
        ofp, parser = dp.ofproto, dp.ofproto_parser
        in_port = msg.match["in_port"]
        headers = packet.Packet(msg.data).get_protocols(ethernet.ethernet)
        if not headers:
            self.logger.warning(
                "[ACL] sem Ethernet dpid=%s bytes=%s", dp.id, len(msg.data)
            )
            return
        eth = headers[0]
        if eth.ethertype == ether_types.ETH_TYPE_LLDP:
            self.logger.debug("[ACL] LLDP ignorado em dpid=%s", dp.id)
            return

        ports = self.mac_to_port.setdefault(dp.id, {})
        ports[eth.src] = in_port
        out_port = ports.get(eth.dst, ofp.OFPP_FLOOD)
        actions = [parser.OFPActionOutput(out_port)]

        self.logger.info(
            "PACKET_IN dpid=%s in=%s src=%s dst=%s type=0x%04x out=%s",
            dp.id,
            in_port,
            eth.src,
            eth.dst,
            eth.ethertype,
            "FLOOD" if out_port == ofp.OFPP_FLOOD else out_port,
        )
        if out_port != ofp.OFPP_FLOOD:
            match = parser.OFPMatch(in_port=in_port, eth_src=eth.src, eth_dst=eth.dst)
            self.add_flow(dp, 1, match, actions, idle=30, table_id=1)

        # Encaminhar também a trama que provocou o PACKET_IN.
        data = msg.data if msg.buffer_id == ofp.OFP_NO_BUFFER else None
        dp.send_msg(
            parser.OFPPacketOut(
                datapath=dp,
                buffer_id=msg.buffer_id,
                in_port=in_port,
                actions=actions,
                data=data,
            )
        )
        self.logger.debug("[ACL] PACKET_OUT enviado dpid=%s", dp.id)
