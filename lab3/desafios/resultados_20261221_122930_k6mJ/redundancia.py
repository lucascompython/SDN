from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, set_ev_cls
from ryu.ofproto import ofproto_v1_3


class Redundancia(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]
    GROUP = 10

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def setup(self, ev):
        dp = ev.msg.datapath
        o, p = dp.ofproto, dp.ofproto_parser
        if dp.id not in (1, 2):
            return
        buckets = [
            p.OFPBucket(
                weight=0,
                watch_port=port,
                watch_group=o.OFPG_ANY,
                actions=[p.OFPActionOutput(port)],
            )
            for port in (3, 4)
        ]
        dp.send_msg(p.OFPGroupMod(dp, o.OFPGC_DELETE, o.OFPGT_FF, self.GROUP, []))
        dp.send_msg(p.OFPBarrierRequest(dp))
        dp.send_msg(p.OFPGroupMod(dp, o.OFPGC_ADD, o.OFPGT_FF, self.GROUP, buckets))
        dp.send_msg(p.OFPBarrierRequest(dp))

        def flow(priority, actions, **fields):
            inst = [p.OFPInstructionActions(o.OFPIT_APPLY_ACTIONS, actions)]
            dp.send_msg(
                p.OFPFlowMod(
                    datapath=dp,
                    priority=priority,
                    match=p.OFPMatch(**fields),
                    instructions=inst,
                )
            )

        # Só as portas dos hosts podem enviar para o grupo. Nunca devolver
        # uma trama recebida de outro switch para uma das ligações paralelas.
        local = (1, 2) if dp.id == 1 else (3, 4)
        for port, host in enumerate(local, 1):
            flow(100, [p.OFPActionOutput(port)], eth_dst="00:00:00:00:00:%02x" % host)
        for port in (1, 2):
            flow(
                10,
                [p.OFPActionOutput(3 - port), p.OFPActionGroup(self.GROUP)],
                in_port=port,
                eth_dst="ff:ff:ff:ff:ff:ff",
            )
            flow(1, [p.OFPActionGroup(self.GROUP)], in_port=port)
        for port in (3, 4):
            flow(
                10,
                [p.OFPActionOutput(1), p.OFPActionOutput(2)],
                in_port=port,
                eth_dst="ff:ff:ff:ff:ff:ff",
            )
        self.logger.info("s%s grupo FF 10, principal=3 reserva=4", dp.id)
