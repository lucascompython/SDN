import json
from pathlib import Path

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from ryu.lib.packet import ether_types, ethernet, packet
from ryu.ofproto import ofproto_v1_3

POLICY = Path(__file__).resolve().parents[1] / "politicas" / "firewall.json"
PROTO = {"icmp": 1, "tcp": 6, "udp": 17}


class Firewall(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mac_to_port = {}
        with POLICY.open(encoding="utf-8") as file:
            self.rules = [self.match_fields(rule) for rule in json.load(file)]
        self.logger.info("[C] %s regras lidas de %s", len(self.rules), POLICY)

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
                    match=parser.OFPMatch(**fields),
                    instructions=[],
                )
            )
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

        self.install_acl(dp)

        # A table-miss permanece ativa mesmo quando as regras aprendidas expiram.
        controller = parser.OFPActionOutput(ofp.OFPP_CONTROLLER, ofp.OFPCML_NO_BUFFER)
        self.add_flow(dp, 0, parser.OFPMatch(), [controller], table_id=1)
        self.logger.info(
            "[C] dpid=%s ACL enviada (tabela 0), table-miss enviada (tabela 1)", dp.id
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
                "[C] sem Ethernet dpid=%s bytes=%s", dp.id, len(msg.data)
            )
            return
        eth = headers[0]
        if eth.ethertype == ether_types.ETH_TYPE_LLDP:
            self.logger.debug("[C] LLDP ignorado em dpid=%s", dp.id)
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
        self.logger.debug("[C] PACKET_OUT enviado dpid=%s", dp.id)
