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

# Parte C

Adaptei o switch de aprendizagem da Parte B em [apps/firewall.py](apps/firewall.py). Separei as regras de bloqueio do código em [politicas/firewall.json](politicas/firewall.json). Para o ensaio inicial usei a seguinte política.

```json
[
    {
        "proto": "tcp",
        "src": "10.0.0.1",
        "dst": "10.0.0.3",
        "dst_port": 22,
        "action": "deny"
    },
    { "proto": "icmp", "src": "10.0.0.2", "dst": "10.0.0.4", "action": "deny" }
]
```

Iniciei o Ryu e o Mininet em terminais separados a partir de `~/SDN`.

```bash
# Terminal 1
ryu-manager --verbose --ofp-tcp-listen-port 6653 lab3/apps/firewall.py

# Terminal 2
sudo python3 lab3/topologias/lab3.py
```

## C.1 - Testes e contadores da tabela 0

Antes de gerar tráfego, confirmei com `dump-flows` que cada switch tinha duas regras de bloqueio, uma passagem para a tabela 1 e uma _table-miss_ nessa tabela. Todos os contadores estavam a zero.

Iniciei um servidor HTTP na porta TCP 22 de h3. Assim, consegui testar a filtragem pela porta de destino sem depender de um serviço SSH.

```text
mininet> h3 python3 -m http.server 22 &
```

| Comando no Mininet         | Resultado observado                               |
| -------------------------- | ------------------------------------------------- |
| `h1 curl -m 3 10.0.0.3:22` | A ligação expirou ao fim de 3001 ms.              |
| `h2 curl -m 3 10.0.0.3:22` | Recebi a página HTML com a listagem do diretório. |
| `h2 ping -c 2 h4`          | Perdi os dois pedidos (100% de perdas).           |
| `h1 ping -c 2 h4`          | Recebi as duas respostas em 23,2 ms e 0,243 ms.   |

```text
mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s1 table=0
mininet> sh ovs-ofctl -O OpenFlow13 dump-flows s2 table=0
```

| Regra da tabela 0          | s1 · pacotes | s1 · bytes | s2 · pacotes | s2 · bytes |
| -------------------------- | -----------: | ---------: | -----------: | ---------: |
| DROP TCP h1 → h3, porta 22 |            2 |        148 |            0 |          0 |
| DROP ICMP h2 → h4          |            2 |        196 |            0 |          0 |
| GOTO_TABLE:1               |           28 |       2455 |           28 |       2455 |

Os dois emissores estão ligados a s1. As regras de prioridade 100 descartaram os quatro pacotes nesse switch, antes de atravessarem a ligação para s2. O acesso de h2 ao mesmo servidor confirmou que o serviço estava disponível durante o teste.

## C.2 - Porque é que a ACL é proativa e o encaminhamento é reativo?

Instalei a ACL na tabela 0 quando cada switch se ligou ao Ryu. A política já era conhecida, pelo que o switch pôde descartar o primeiro pacote proibido sem consultar o controlador. As regras de bloqueio têm prioridade 100 e uma lista de instruções vazia. A regra de prioridade 0 encaminha o restante tráfego para a tabela 1.

Na tabela 1, o controlador aprende a localização dos hosts à medida que recebe eventos `PACKET_IN`. Quando conhece a porta de destino, instala uma regra de prioridade 1 com `idle_timeout=30`. Assim, só ocupo espaço com os fluxos observados e o switch encaminha localmente as tramas seguintes. Mesmo quando já existe uma regra para um par de endereços MAC, a ACL continua a ser aplicada primeiro.

Confirmei a separação com `dump-flows` na tabela 1. Por exemplo, no sentido h1 → h4 observei a saída pela porta 3 de s1 e pela porta 2 de s2. A _table-miss_ desta tabela contabilizou 10 pacotes e 508 bytes em cada switch.

## C.3 - O que acontece às regras antigas quando reinicio o controlador?

Mantive o Mininet em execução, parei o Ryu e alterei apenas o campo `src` da regra ICMP de `10.0.0.2` para `10.0.0.1`. Reiniciei o controlador com o mesmo comando. O log confirmou a leitura de duas regras.

```text
[C] 2 regras lidas de /home/mininet/SDN/lab3/politicas/firewall.json
[C] dpid=1 ACL enviada (tabela 0), table-miss enviada (tabela 1)
[C] dpid=2 ACL enviada (tabela 0), table-miss enviada (tabela 1)
```

Encontrei **três regras de bloqueio em cada switch**. Em s1, a regra ICMP de h2 já tinha 279,642 s e a nova regra de h1 tinha apenas 9,134 s. Em s2, as durações eram 284,333 s e 13,811 s, respetivamente. A regra TCP manteve os mesmos critérios e a mesma prioridade, pelo que a sua reinstalação não criou uma segunda entrada.

Repeti os dois pings. Tanto `h2 ping -c 2 h4` como `h1 ping -c 2 h4` deram 100% de perdas. Comparei os contadores de s1 imediatamente antes e depois destes testes.

| Regra em s1           | Pacotes antes | Pacotes depois | Variação |
| --------------------- | ------------: | -------------: | -------: |
| TCP h1 → h3, porta 22 |             2 |              2 |        0 |
| ICMP h2 → h4 (antiga) |             2 |              4 |       +2 |
| ICMP h1 → h4 (nova)   |             0 |              2 |       +2 |
| GOTO_TABLE:1          |            28 |             32 |       +4 |

O aumento de 2 para 4 pacotes na regra antiga demonstrou que continuava a bloquear h2. O Ryu recebeu apenas eventos ARP (`0x0806`) durante esta repetição. Exemplos do log de s1 permitem distinguir o destino Ethernet da decisão de saída.

```text
PACKET_IN dpid=1 in=2 src=00:00:00:00:00:02 dst=00:00:00:00:00:04 type=0x0806 out=FLOOD
PACKET_IN dpid=1 in=1 src=00:00:00:00:00:01 dst=00:00:00:00:00:04 type=0x0806 out=3
```

A ACL filtra IPv4 (`0x0800`), pelo que as tramas ARP passaram para a tabela 1. Os quatro pacotes adicionais nessa passagem totalizaram 168 bytes, correspondentes a quatro tramas de 42 bytes. Após o reinício, o Ryu ainda desconhecia a porta de h4 quando recebeu a primeira trama de h2. Por isso, escolheu FLOOD mesmo com um MAC de destino unicast. Depois de aprender a porta de h4, já conseguiu enviar a trama de h1 pela porta 3.

**Como remover as regras antigas sem reiniciar o Mininet?** As regras da ACL não têm temporizador de expiração. Alterar a origem cria um critério diferente, pelo que a nova regra pode coexistir com a anterior. Para corrigir este caso, enviaria a cada switch um `OFPFlowMod` com `OFPFC_DELETE_STRICT`, tabela 0, prioridade 100 e os critérios exatos da regra ICMP antiga, com `OFPP_ANY` e `OFPG_ANY`. Manteria a regra de passagem e a tabela 1 intactas.

Para automatizar futuras atualizações, atribuiria um `cookie` próprio a cada versão da ACL. Instalaria a nova política, confirmaria o processamento com uma barreira OpenFlow e removeria a versão anterior com `OFPFC_DELETE`, `cookie` e `cookie_mask` na tabela 0. No ensaio, todas as entradas tinham `cookie=0x0`, pelo que esse valor, por si só, não distinguia as regras antigas das novas.

# Parte D

Acrescentei a [apps/firewall.py](apps/firewall.py) o tratamento de `PORT_STATUS` e `FLOW_REMOVED`. Ativei a flag `OFPFF_SEND_FLOW_REM` nas regras aprendidas da tabela 1 e confirmei a presença de `send_flow_rem` no resultado de `dump-flows`. Guardei um [excerto do log](logs/ryu.log) com os eventos e as operações de limpeza.

```bash
# Terminal 1, em ~/SDN
mkdir -p lab3/logs
ryu-manager --verbose --ofp-tcp-listen-port 6653 --log-file lab3/logs/ryu.log lab3/apps/firewall.py

# Terminal 2, em ~/SDN
sudo python3 lab3/topologias/lab3.py
```

## D.1 - Queda e recuperação da ligação entre s1 e s2

Gerei tráfego entre h1 e h4 antes de desligar a ligação. Nos dois switches, a porta 3 liga ao outro switch. Usei h2, que está ligado ao mesmo switch que h1, para confirmar que a comunicação local se mantinha.

| Estado da ligação      | Comando no Mininet     | Respostas | Perdas |
| ---------------------- | ---------------------- | --------: | -----: |
| Inicial                | `h1 ping -c 3 h4`      |       3/3 |     0% |
| Após `link s1 s2 down` | `h1 ping -c 2 -W 1 h4` |       0/2 |   100% |
| Ainda desligada        | `h1 ping -c 2 h2`      |       2/2 |     0% |
| Após `link s1 s2 up`   | `h1 ping -c 3 h4`      |       3/3 |     0% |

Selecionei as linhas de `PORT_STATUS` pela ordem em que surgiram no log.

```text
PORT_STATUS s1 porta=3 motivo=MODIFY estado=UP
PORT_STATUS s1 porta=3 motivo=MODIFY estado=DOWN
PORT_STATUS s2 porta=3 motivo=MODIFY estado=UP
PORT_STATUS s2 porta=3 motivo=MODIFY estado=DOWN
PORT_STATUS s1 porta=3 motivo=MODIFY estado=DOWN
PORT_STATUS s2 porta=3 motivo=MODIFY estado=UP
PORT_STATUS s1 porta=3 motivo=MODIFY estado=UP
```

O Ryu recebeu várias notificações `MODIFY` para a mesma porta. A aplicação faz a limpeza a cada notificação. No primeiro evento registado para a porta 3 de cada switch, removi a associação de h4 em s1 e a de h1 em s2. Nas notificações seguintes, a lista de MACs a remover já estava vazia.

```text
LIMPEZA s1 porta=3 macs_removidos=['00:00:00:00:00:04'] DELETE tabela=1 out_port=3
LIMPEZA s2 porta=3 macs_removidos=['00:00:00:00:00:01'] DELETE tabela=1 out_port=3
FLOW_REMOVED s1 tabela=1 motivo=DELETE pacotes=3 bytes=238 duracao=14s match=OFPMatch(oxm_fields={'in_port': 1, 'eth_src': '00:00:00:00:00:01', 'eth_dst': '00:00:00:00:00:04'})
FLOW_REMOVED s2 tabela=1 motivo=DELETE pacotes=4 bytes=336 duracao=15s match=OFPMatch(oxm_fields={'in_port': 2, 'eth_src': '00:00:00:00:00:04', 'eth_dst': '00:00:00:00:00:01'})
```

Comparei a tabela 1 antes e depois da queda com `sh ovs-ofctl -O OpenFlow13 dump-flows s1 table=1` e repeti a consulta para s2. Em s1 desapareceu a regra h1 → h4 e em s2 desapareceu a regra h4 → h1. Ambas usavam a porta 3 como **saída**. As regras que usavam essa porta como **entrada** permaneceram instaladas e expiraram por inatividade aos 35 s de duração. O filtro `out_port=3` explica a diferença.

## D.2 - Expiração e volume de tráfego

Executei `h1 ping -c 10 h3` e recebi as dez respostas em cerca de 9,2 s. Após `sh sleep 45`, consultei novamente os dois switches. Em cada um restavam as duas regras de bloqueio, a passagem para a tabela 1 e a regra _table-miss_ dessa tabela.

```text
FLOW_REMOVED s1 tabela=1 motivo=IDLE_TIMEOUT pacotes=11 bytes=1022 duracao=39s match=OFPMatch(oxm_fields={'in_port': 3, 'eth_src': '00:00:00:00:00:03', 'eth_dst': '00:00:00:00:00:01'})
FLOW_REMOVED s1 tabela=1 motivo=IDLE_TIMEOUT pacotes=10 bytes=924 duracao=39s match=OFPMatch(oxm_fields={'in_port': 1, 'eth_src': '00:00:00:00:00:01', 'eth_dst': '00:00:00:00:00:03'})
```

| Sentido | Pacotes por switch | Bytes por switch | Duração da regra |
| ------- | -----------------: | ---------------: | ---------------: |
| h1 → h3 |                 10 |              924 |             39 s |
| h3 → h1 |                 11 |             1022 |             39 s |

Obtive os mesmos valores em s1 e s2. Em s1, as duas regras contabilizaram **21 pacotes e 1946 bytes**. Como o tráfego atravessou ambos os switches, somar os contadores dos dois duplicaria a contagem. Os critérios das regras são Ethernet, pelo que os contadores podem incluir ARP além de ICMP.

Os 39 s representam o tempo total desde a instalação da regra. O `idle_timeout=30` conta a partir da última utilização. Os cerca de 9 s de tráfego seguidos de 30 s sem correspondências explicam a duração observada.

## D.3 - O que aconteceria sem a limpeza no PORT_STATUS?

Sem a limpeza, o controlador manteria os MACs associados à porta antiga e os switches poderiam continuar a selecionar essa saída para tramas que correspondessem às regras existentes. Nessa situação, o tráfego poderia perder-se sem gerar novos `PACKET_IN`, atrasando a aprendizagem de uma nova localização.

Os 30 s são de **inatividade**. Se continuarem a chegar tramas que correspondam à regra, esta pode permanecer instalada durante mais de 30 s, mesmo que a saída esteja indisponível. Além disso, a expiração no switch não apaga por si só o MAC no controlador. Por isso, removi tanto as associações MAC–porta como as regras de saída afetadas.

Nesta topologia há uma única ligação entre s1 e s2. A limpeza evita reutilizar decisões desatualizadas, mas a comunicação entre switches só pode ser restabelecida quando a ligação voltar a estar ativa.

# Desafios

Ver [desafios](./desafios/).
