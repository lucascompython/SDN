# Parte A

Reutilizei a topologia do Lab 2 e liguei os dois switches ao Ryu em `127.0.0.1:6653`. Confirmei com `net` que a porta 3 liga os switches entre si.

| Switch | Porta 1 | Porta 2 | Porta 3 |
| ------ | ------- | ------- | ------- |
| s1     | h1      | h2      | s2      |
| s2     | h3      | h4      | s1      |

A partir de `~/SDN`, iniciei o controlador e o Mininet em terminais separados.

```bash
# Terminal 1
ryu-manager --verbose --ofp-tcp-listen-port 6653 ryu.app.simple_switch_13

# Terminal 2
sudo python3 lab3/topologias/lab3.py
```

## A.1 - Que regra é instalada quando o switch se liga?

No log identifiquei os dois switches pelos valores `datapath_id=1` e `datapath_id=2`. Ambos negociaram OpenFlow 1.3 (`version=0x4`). Antes do ping, consultei as tabelas de fluxos.

```text
mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s1
 cookie=0x0, duration=33.584s, table=0, n_packets=0, n_bytes=0, priority=0 actions=CONTROLLER:65535
mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s2
 cookie=0x0, duration=38.533s, table=0, n_packets=0, n_bytes=0, priority=0 actions=CONTROLLER:65535
```

Encontrei apenas a regra _table-miss_ na tabela 0 de cada switch. Durante a configuração (`CONFIG_DISPATCHER`), o método `switch_features_handler()` trata o evento `EventOFPSwitchFeatures` e chama `add_flow()`, que envia uma mensagem `FLOW_MOD`.

A regra tem prioridade 0 e um critério vazio (`OFPMatch()`). Quando nenhuma regra de prioridade superior corresponde à trama, a ação `CONTROLLER:65535` envia-a por inteiro ao controlador num `PACKET_IN`. O valor 65535 corresponde a `OFPCML_NO_BUFFER`.

## A.2 - O que aconteceu durante o primeiro ping?

```text
mininet> h1 ping -c 3 h3
PING 10.0.0.3 (10.0.0.3) 56(84) bytes of data.
64 bytes from 10.0.0.3: icmp_seq=1 ttl=64 time=24.4 ms
64 bytes from 10.0.0.3: icmp_seq=2 ttl=64 time=0.350 ms
64 bytes from 10.0.0.3: icmp_seq=3 ttl=64 time=0.066 ms

--- 10.0.0.3 ping statistics ---
3 packets transmitted, 3 received, 0% packet loss, time 2015ms
rtt min/avg/max/mdev = 0.066/8.257/24.356/11.384 ms
```

Copiei do terminal do Ryu as seis linhas seguintes. Cada uma foi precedida por `EVENT ofp_event->SimpleSwitch13 EventOFPPacketIn`, que indica a entrega do evento à aplicação. No estado `MAIN_DISPATCHER`, o método `_packet_in_handler()` regista, por ordem, o DPID, o MAC de origem, o MAC de destino e a porta de entrada.

```text
packet in 1 00:00:00:00:00:01 ff:ff:ff:ff:ff:ff 1
packet in 2 00:00:00:00:00:01 ff:ff:ff:ff:ff:ff 3
packet in 2 00:00:00:00:00:03 00:00:00:00:00:01 1
packet in 1 00:00:00:00:00:03 00:00:00:00:00:01 3
packet in 1 00:00:00:00:00:01 00:00:00:00:00:03 1
packet in 2 00:00:00:00:00:01 00:00:00:00:00:03 3
```

O log mostra os endereços Ethernet. Para identificar os protocolos, usei a sequência do ping e os contadores dos switches.

| Linha | Trama inferida                   | Decisão do controlador                                                                 |
| ----- | -------------------------------- | -------------------------------------------------------------------------------------- |
| 1     | Pedido ARP de h1 em s1           | Aprende que h1 está na porta 1 e envia o pedido em FLOOD pelas portas 2 e 3.           |
| 2     | Mesmo pedido em s2               | Aprende que h1 é alcançável pela porta 3 e envia o pedido pelas portas 1 e 2.          |
| 3     | Resposta ARP de h3 em s2         | Aprende o MAC de h3 na porta 1. Já conhece h1 e instala a regra da porta 1 para a 3.   |
| 4     | Mesma resposta em s1             | Aprende o MAC de h3 na porta 3 e instala a regra da porta 3 para a 1, em direção a h1. |
| 5     | Primeiro ICMP Echo Request em s1 | Já conhece h3 e instala a regra da porta 1 para a 3.                                   |
| 6     | Mesmo pedido ICMP em s2          | Instala a regra da porta 3 para a 1 e encaminha o pedido para h3.                      |

Voltei a executar `dump-flows` nos dois switches. Resumi as entradas da tabela 0 indicando os hosts pelos respetivos nomes.

| Switch | Prioridade | Origem → destino | Entrada | Ação             | Pacotes | Bytes |
| ------ | ---------: | ---------------- | ------: | ---------------- | ------: | ----: |
| s1     |          1 | h3 → h1          |       3 | output:1         |       4 |   336 |
| s1     |          1 | h1 → h3          |       1 | output:3         |       3 |   238 |
| s1     |          0 | Qualquer         |       — | CONTROLLER:65535 |       3 |   182 |
| s2     |          1 | h3 → h1          |       1 | output:3         |       4 |   336 |
| s2     |          1 | h1 → h3          |       3 | output:1         |       3 |   238 |
| s2     |          0 | Qualquer         |       — | CONTROLLER:65535 |       3 |   182 |

Em cada switch, a regra _table-miss_ contabilizou três tramas e 182 bytes, o que é compatível com duas tramas ARP de 42 bytes e um pedido ICMP de 98 bytes. As três tramas passaram pelos dois switches, originando os seis eventos.

A primeira resposta ICMP já correspondeu às regras instaladas para a resposta ARP. Verifiquei no código que o controlador usa apenas `in_port`, `eth_src` e `eth_dst` como critérios. Assim, a mesma regra serve para ARP e ICMP no mesmo sentido. O primeiro RTT de 24,4 ms é compatível com o tempo adicional de resolução ARP e intervenção do controlador. Nos pedidos seguintes medi 0,350 ms e 0,066 ms, sem novos eventos no log.

## A.3 - Porque é utilizado FLOOD sem instalar uma regra?

O controlador aprende a porta a partir do MAC de origem. Quando ainda desconhece a porta do destino, escolhe `OFPP_FLOOD` e usa um `PACKET_OUT` para encaminhar a trama pelas portas elegíveis exceto a de entrada. A condição `if out_port != ofproto.OFPP_FLOOD` impede a instalação de uma regra de inundação que continuaria a ser aplicada mesmo depois de o controlador aprender o destino.

Neste ensaio, a primeira trama tinha como destino o endereço de broadcast. O primeiro pedido ICMP já tinha um destino unicast conhecido graças à resposta ARP, pelo que o controlador instalou regras específicas logo nesse pedido.

## A.4 - Porque é que mac_to_port é indexado pelo DPID?

A partir das portas de entrada registadas no log, reconstruí a tabela de aprendizagem de cada switch.

| MAC de destino         | Porta em s1 (DPID 1) | Porta em s2 (DPID 2) |
| ---------------------- | -------------------: | -------------------: |
| 00:00:00:00:00:01 (h1) |                    1 |                    3 |
| 00:00:00:00:00:03 (h3) |                    3 |                    1 |

Para chegar a h1, s1 usa a porta 1 e s2 usa a porta 3. Se guardasse uma única porta por MAC, a aprendizagem em s2 substituiria a associação válida em s1. Com `self.mac_to_port[dpid][src] = in_port`, o Ryu mantém as duas associações e escolhe a saída correta em cada switch.

# Parte B

Completei o esqueleto em [apps/learning_switch.py](apps/learning_switch.py). Mantive a topologia da Parte A e executei os seguintes comandos em terminais separados, a partir de `~/SDN`.

```bash
# Terminal 1
ryu-manager --verbose --ofp-tcp-listen-port 6653 lab3/apps/learning_switch.py

# Terminal 2
sudo python3 lab3/topologias/lab3.py
```

## B.1 - Comparação com as regras manuais do Lab 2

No Lab 2 defini as regras em ficheiros e instalei-as com `ovs-ofctl`. Nesta experiência, o Ryu instala a _table-miss_ assim que cada switch se liga. Depois aprende a porta de origem por DPID e, se conhecer a porta do destino, envia um `FLOW_MOD` para instalar a regra. Uso um `PACKET_OUT` para encaminhar a própria trama que desencadeou a decisão.

O mecanismo de encaminhamento é o mesmo nas duas práticas. O switch compara a trama com os critérios das regras, seleciona a de maior prioridade entre as que correspondem e aplica as ações. O que mudou foi quem escolhe a porta de saída e quando a regra é instalada. Por exemplo, para chegar de h1 a h4, o controlador aprendeu que s1 deve usar a porta 3 e s2 a porta 2.

Após medir o RTT entre h1 e h4, testei todos os pares de hosts.

```text
mininet> pingall
*** Ping: testing ping reachability
h1 -> h2 h3 h4
h2 -> h1 h3 h4
h3 -> h1 h2 h4
h4 -> h1 h2 h3
*** Results: 0% dropped (12/12 received)
```

Consultei as tabelas com os comandos seguintes. Transcrevi a regra de h1 para h4 em cada switch.

```text
mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s1
 cookie=0x0, duration=11.790s, table=0, n_packets=8, n_bytes=672, idle_timeout=30, priority=1,in_port="s1-eth1",dl_src=00:00:00:00:00:01,dl_dst=00:00:00:00:00:04 actions=output:"s1-eth3"
mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s2
 cookie=0x0, duration=16.454s, table=0, n_packets=8, n_bytes=672, idle_timeout=30, priority=1,in_port="s2-eth3",dl_src=00:00:00:00:00:01,dl_dst=00:00:00:00:00:04 actions=output:"s2-eth2"
```

Contei **10 regras aprendidas e uma table-miss por switch**. Dos seis pares de hosts, quatro atravessam a ligação entre switches. Cada switch encaminha ainda um par local, h1–h2 em s1 ou h3–h4 em s2. Com duas direções por par, obtive 2 × (4 + 1) = 10 regras de prioridade 1 por switch.

## B.2 - RTT do primeiro ping e dos seguintes

```text
mininet> h1 ping -c 5 h4
PING 10.0.0.4 (10.0.0.4) 56(84) bytes of data.
64 bytes from 10.0.0.4: icmp_seq=1 ttl=64 time=37.5 ms
64 bytes from 10.0.0.4: icmp_seq=2 ttl=64 time=1.21 ms
64 bytes from 10.0.0.4: icmp_seq=3 ttl=64 time=0.087 ms
64 bytes from 10.0.0.4: icmp_seq=4 ttl=64 time=0.094 ms
64 bytes from 10.0.0.4: icmp_seq=5 ttl=64 time=0.074 ms

--- 10.0.0.4 ping statistics ---
5 packets transmitted, 5 received, 0% packet loss, time 4053ms
rtt min/avg/max/mdev = 0.074/7.789/37.481/14.852 ms
```

Medi **37,5 ms no primeiro pedido** e uma média de **0,366 ms nos quatro seguintes**, calculada a partir dos valores apresentados. No log, distingui a resolução ARP inicial (`0x0806`) do tráfego IPv4 (`0x0800`). No início da sessão já tinha testado h1 e h4 com três pedidos. Antes do `pingall`, observei a seguinte sequência de IPv4 nos dois sentidos.

```text
PACKET_IN dpid=1 in=1 src=00:00:00:00:00:01 dst=00:00:00:00:00:04 type=0x0800 out=3
PACKET_IN dpid=2 in=3 src=00:00:00:00:00:01 dst=00:00:00:00:00:04 type=0x0800 out=2
PACKET_IN dpid=2 in=2 src=00:00:00:00:00:04 dst=00:00:00:00:00:01 type=0x0800 out=3
PACKET_IN dpid=1 in=3 src=00:00:00:00:00:04 dst=00:00:00:00:00:01 type=0x0800 out=1
```

O primeiro pedido e a primeira resposta passaram pelo controlador nos dois switches. O processamento dos eventos e a instalação das regras acrescentaram tempo à primeira troca. Os quatro pedidos seguintes aproveitaram as regras existentes, sem novos `PACKET_IN` para este par até ao início do `pingall`. O log não mostra uma nova resolução ARP por broadcast nesta sequência.

## B.3 - LLDP e expiração das regras

**Se retirasse o `return` do LLDP**, a aplicação trataria as tramas de descoberta que chegassem ao controlador como tráfego normal. Poderia aprender o MAC de origem de uma porta de switch e enviar a trama em FLOOD, interferindo com a descoberta de ligações. O efeito dependeria da presença dessas tramas. Analisei esta hipótese a partir do código.

**Se omitisse o `idle_timeout`**, o valor por omissão seria 0. Como também não defini um `hard_timeout`, as regras permaneceriam instaladas mesmo sem tráfego, até serem removidas ou substituídas. Uma regra desatualizada poderia continuar a encaminhar tráfego para a porta errada após a mudança de um host.

Para verificar a expiração com `idle_timeout=30`, deixei a rede sem tráfego e voltei a consultar as duas tabelas.

```text
mininet> sh sleep 40
mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s1
 cookie=0x0, duration=223.976s, table=0, n_packets=18, n_bytes=1148, priority=0 actions=CONTROLLER:65535
mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s2
 cookie=0x0, duration=229.211s, table=0, n_packets=18, n_bytes=1148, priority=0 actions=CONTROLLER:65535
```

Só encontrei a _table-miss_ em cada switch. Confirmei que as regras aprendidas expiraram entre as consultas. O campo `duration` indica a idade da regra que permaneceu instalada, pelo que estes resultados não permitem determinar o segundo exato da remoção.

### Repetição do ping após a expiração

```text
mininet> h1 ping -c 3 h4
64 bytes from 10.0.0.4: icmp_seq=1 ttl=64 time=18.3 ms
64 bytes from 10.0.0.4: icmp_seq=2 ttl=64 time=1.31 ms
64 bytes from 10.0.0.4: icmp_seq=3 ttl=64 time=0.075 ms
```

| Momento                       | Regras aprendidas por switch | Pacotes na table-miss por switch | Bytes na table-miss por switch |
| ----------------------------- | ---------------------------: | -------------------------------: | -----------------------------: |
| Após o pingall                |                           10 |                               18 |                           1148 |
| Após o período de inatividade |                            0 |                               18 |                           1148 |
| Após repetir o ping           |                            2 |                               20 |                           1344 |

Cada _table-miss_ registou mais dois pacotes e 196 bytes. No final do log, identifiquei quatro `PACKET_IN` IPv4, dois por switch, com as mesmas portas de saída do excerto de B.2. Logo no primeiro pedido, o controlador escolheu a porta 3 em s1 e a porta 2 em s2 sem recorrer a FLOOD. Assim, confirmei que as regras expiraram nos switches enquanto o Ryu manteve as associações MAC–porta em `mac_to_port`.
