from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from ryu.lib.packet import ether_types, ethernet, packet
from ryu.ofproto import ofproto_v1_3


class LearningSwitch(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mac_to_port = {}

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        dp = ev.msg.datapath
        ofp, parser = dp.ofproto, dp.ofproto_parser
        self.mac_to_port[dp.id] = {}

        # A table-miss permanece ativa mesmo quando as regras aprendidas expiram.
        controller = parser.OFPActionOutput(ofp.OFPP_CONTROLLER, ofp.OFPCML_NO_BUFFER)
        self.add_flow(dp, 0, parser.OFPMatch(), [controller])
        self.logger.info("[B3] dpid=%s table-miss instalada", dp.id)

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
                "[B3] sem Ethernet dpid=%s bytes=%s", dp.id, len(msg.data)
            )
            return
        eth = headers[0]
        if eth.ethertype == ether_types.ETH_TYPE_LLDP:
            self.logger.debug("[B3] LLDP ignorado em dpid=%s", dp.id)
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
            self.add_flow(dp, 1, match, actions, idle=30)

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
        self.logger.debug("[B3] PACKET_OUT enviado dpid=%s", dp.id)
