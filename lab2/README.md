# Parte A - Anatomia de uma regra

## 1. Saída do dump-flows depois do primeiro ping e explicação dos contadores

Depois de instalar as duas regras de encaminhamento entre h1 e h2, executei um ping, que apresentou 0% de perda de pacotes.

**Output do dump-flows:**

```text
cookie=0x0, duration=65.586s, table=0, n_packets=5, n_bytes=378, priority=100,in_port="s1-eth1" actions=output:"s1-eth2"
cookie=0x0, duration=54.654s, table=0, n_packets=5, n_bytes=378, priority=100,in_port="s1-eth2" actions=output:"s1-eth1"
```

Ambas as regras contabilizaram 5 pacotes (`n_packets=5`) e 378 bytes (`n_bytes=378`). Apesar de ter enviado apenas três pedidos ICMP, os contadores também incluem tráfego adicional, nomeadamente ARP, necessário para a resolução dos endereços MAC.

## 2. Porque falha o ping depois da regra de prioridade 200 e o que acontece passados 10 segundos?

Instalei a seguinte regra:

```bash
ovs-ofctl -O OpenFlow13 add-flow s1 "priority=200,in_port=1,idle_timeout=10,actions=drop"
```

O ping passou a apresentar 100% de perda de pacotes, uma vez que a nova regra tem uma prioridade superior à regra de encaminhamento original (200 em vez de 100). Assim, os pacotes provenientes da porta 1 são descartados em vez de encaminhados para a porta 2.

Através do `dump-flows`, verifiquei que a regra descartou 3 pacotes, correspondentes a 126 bytes.

Após 10 segundos sem receber tráfego correspondente à regra, esta foi automaticamente removida devido ao `idle_timeout=10`.

Confirmei a remoção através do `dump-flows` e voltei a realizar o ping, que apresentou 0% de perda de pacotes.

## 3. Que regras o del-flows s1 "in_port=1" apagou e quais ficaram?

Executei o seguinte comando:

```bash
ovs-ofctl -O OpenFlow13 del-flows s1 "in_port=1"
```

Este comando remove todas as regras cujo match corresponde à porta de entrada 1, independentemente da sua prioridade.

Neste caso, apenas removeu a regra de prioridade 100 que encaminhava os pacotes da porta 1 para a porta 2, uma vez que a regra de prioridade 200 já tinha expirado.

**Output do dump-flows após a remoção:**

```text
cookie=0x0, duration=297.257s, table=0, n_packets=12, n_bytes=840, priority=100,in_port="s1-eth2" actions=output:"s1-eth1"
```

Ficou apenas a regra que encaminha os pacotes da porta 2 para a porta 1.

# Parte B - Encaminhamento L2 à mão

## 1. Ficheiros .flows de cada passo e número de regras necessárias em cada switch

Os ficheiros com as regras encontram-se na pasta `regras/`.

| Passo                         | Ficheiros                    | Regras em s1 | Regras em s2 |
| ----------------------------- | ---------------------------- | -----------: | -----------: |
| B1 - Encaminhamento por porta | `b1_s1.flows`, `b1_s2.flows` |            2 |            2 |
| B2 - Encaminhamento por MAC   | `b2_s1.flows`, `b2_s2.flows` |            4 |            4 |
| B2 - Com ARP                  | `b2_arp.flows`               |            5 |            5 |
| B3 - Regra por omissão        | `b3_drop.flows`              |            6 |            6 |

O número de regras apresentado corresponde ao total existente em cada switch no final de cada passo.

### B1 - Encaminhamento por porta

Instalei duas regras em cada switch, utilizando `in_port` e `output`, de forma a permitir apenas a comunicação entre h1 e h3.

**Resultado do pingall:**

```text
*** Ping: testing ping reachability
h1 -> X h3 X
h2 -> X X X
h3 -> h1 X X
h4 -> X X X
*** Results: 83% dropped (2/12 received)
```

O resultado confirma que apenas h1 e h3 conseguem comunicar entre si, mantendo h2 e h4 isolados.

### B2 - Encaminhamento por endereço MAC

Utilizei quatro regras em cada switch para encaminhar os pacotes com base no endereço MAC de destino.

Antes de adicionar a regra de ARP, limpei a cache ARP dos quatro hosts e realizei um ping de h1 para h3.

```text
PING 10.0.0.3 (10.0.0.3) 56(84) bytes of data.
From 10.0.0.1 icmp_seq=1 Destination Host Unreachable
From 10.0.0.1 icmp_seq=2 Destination Host Unreachable
From 10.0.0.1 icmp_seq=3 Destination Host Unreachable

--- 10.0.0.3 ping statistics ---
3 packets transmitted, 0 received, +3 errors, 100% packet loss, time 2021ms
pipe 3
```

O ping falhou porque os pedidos ARP utilizam o endereço MAC de broadcast (`ff:ff:ff:ff:ff:ff`), para o qual não existia nenhuma regra de encaminhamento.

Para resolver este problema, acrescentei a seguinte regra em ambos os switches:

```text
priority=200,arp,actions=flood
```

Esta regra permite distribuir os pedidos ARP pelas restantes portas do switch, permitindo a resolução dos endereços MAC.

**Resultado do pingall após adicionar a regra ARP:**

```text
*** Ping: testing ping reachability
h1 -> h2 h3 h4
h2 -> h1 h3 h4
h3 -> h1 h2 h4
h4 -> h1 h2 h3
*** Results: 0% dropped (12/12 received)
```

Todos os hosts passaram a conseguir comunicar entre si.

### B3 - Regra por omissão

Acrescentei a seguinte regra em ambos os switches:

```text
priority=0,actions=drop
```

Inicialmente, ao realizar um ping para o endereço inexistente `10.0.0.9`, os contadores da regra permaneceram a zero. Isto aconteceu porque os pedidos ARP foram encaminhados pela regra de ARP, mas não receberam resposta, impedindo o envio dos pacotes ICMP.

Para testar a regra por omissão, adicionei uma entrada ARP estática com um endereço MAC inexistente:

```bash
h1 arp -s 10.0.0.9 00:00:00:00:00:09
h1 ping -c 3 10.0.0.9
```

**Contadores da regra em s1:**

```text
cookie=0x0, duration=65.836s, table=0, n_packets=3, n_bytes=294, priority=0 actions=drop
```

**Contadores da regra em s2:**

```text
cookie=0x0, duration=62.938s, table=0, n_packets=0, n_bytes=0, priority=0 actions=drop
```

A regra de s1 descartou três pacotes, correspondentes a 294 bytes. Os contadores de s2 permaneceram a zero, uma vez que os pacotes foram descartados antes de chegarem a esse switch.

## 2. Que vantagem tem o encaminhamento por MAC sobre o encaminhamento por porta quando se acrescenta um host novo?

O encaminhamento por MAC permite distinguir os pacotes pelo endereço de destino, independentemente da porta por onde entram no switch.

Ao acrescentar um novo host, basta adicionar regras de encaminhamento para o seu endereço MAC nos switches relevantes, sem ser necessário alterar as regras dos hosts existentes.

No encaminhamento por porta, as decisões dependem da porta de entrada, o que torna mais difícil encaminhar pacotes provenientes da mesma porta para destinos diferentes.

## 3. O que faria um switch tradicional no passo 2 sem as regras de ARP e quem faz esse trabalho numa rede SDN?

Um switch tradicional encaminha automaticamente os pedidos ARP pelas restantes portas, uma vez que estes utilizam um endereço MAC de broadcast. Também aprende os endereços MAC de origem dos pacotes recebidos, associando-os às respetivas portas na sua tabela MAC.

Numa rede SDN, este comportamento pode ser implementado pelo controlador, que recebe pacotes através de mensagens `PACKET_IN`, aprende os endereços MAC e instala as regras OpenFlow necessárias nos switches.

Neste laboratório, como não existe um controlador ligado, implementei manualmente esse comportamento através das regras OpenFlow.

# Parte C - Firewall L3/L4 e depuração

## 1. Ficheiro de regras de s1 e justificação das prioridades

As regras da firewall encontram-se no ficheiro `regras/c_s1.flows`:

```text
# Permitir ARP
priority=300,arp,actions=normal

# Permitir ICMP de h1 para h3
priority=300,icmp,nw_src=10.0.0.1,nw_dst=10.0.0.3,actions=normal

# Permitir HTTP de h1 para h3
priority=300,tcp,nw_src=10.0.0.1,nw_dst=10.0.0.3,tp_dst=80,actions=normal

# Bloquear o restante trafego IP de h1 para h3
priority=200,ip,nw_src=10.0.0.1,nw_dst=10.0.0.3,actions=drop

# Permitir o restante trafego da rede
priority=10,actions=normal
```

Em s2, utilizei apenas uma regra de encaminhamento normal, presente no ficheiro `regras/c_s2.flows`:

```text
priority=10,actions=normal
```

Utilizei três níveis de prioridade:

- **300:** permitir ARP, ICMP e TCP para a porta 80.
- **200:** bloquear o restante tráfego IPv4 de h1 para h3.
- **10:** permitir todo o restante tráfego da rede.

As regras de permissão de ICMP e HTTP possuem uma prioridade superior à regra de bloqueio, uma vez que estes pacotes também correspondem ao match `ip`. A regra de prioridade 10 é aplicada apenas quando nenhuma das restantes regras corresponde ao pacote.

Após iniciar os serviços HTTP e Netcat em h3, realizei os seguintes testes:

| Teste                  | Resultado                      |
| ---------------------- | ------------------------------ |
| Ping de h1 para h3     | 0% de perda de pacotes         |
| HTTP de h1 para h3     | Ligação bem-sucedida           |
| TCP 2222 de h1 para h3 | Timeout                        |
| Pingall                | 0% de perda de pacotes (12/12) |
| HTTP de h2 para h3     | Ligação bem-sucedida           |

Os resultados confirmam o funcionamento da política de firewall.

## 2. Saída do ofproto/trace para um pacote permitido e para um bloqueado

**Pacote permitido - TCP para a porta 80:**

```text
Flow: tcp,in_port=1,vlan_tci=0x0000,dl_src=00:00:00:00:00:01,dl_dst=00:00:00:00:00:03,nw_src=10.0.0.1,nw_dst=10.0.0.3,nw_tos=0,nw_ecn=0,nw_ttl=0,tp_src=0,tp_dst=80,tcp_flags=0

bridge("s1")
------------
 0. tcp,nw_src=10.0.0.1,nw_dst=10.0.0.3,tp_dst=80, priority 300
    NORMAL
     -> forwarding to learned port

Final flow: unchanged
Megaflow: recirc_id=0,eth,tcp,in_port=1,dl_src=00:00:00:00:00:01,dl_dst=00:00:00:00:00:03,nw_src=10.0.0.1,nw_dst=10.0.0.3,nw_frag=no,tp_dst=80
Datapath actions: 4
```

O pacote correspondeu à regra de prioridade 300, sendo encaminhado através da ação `NORMAL`.

**Pacote bloqueado - TCP para a porta 2222:**

```text
Flow: tcp,in_port=1,vlan_tci=0x0000,dl_src=00:00:00:00:00:01,dl_dst=00:00:00:00:00:03,nw_src=10.0.0.1,nw_dst=10.0.0.3,nw_tos=0,nw_ecn=0,nw_ttl=0,tp_src=0,tp_dst=2222,tcp_flags=0

bridge("s1")
------------
 0. ip,nw_src=10.0.0.1,nw_dst=10.0.0.3, priority 200
    drop

Final flow: unchanged
Megaflow: recirc_id=0,eth,tcp,in_port=1,nw_src=10.0.0.1,nw_dst=10.0.0.3,nw_frag=no,tp_dst=0x800/0xf800
Datapath actions: drop
```

Como não existe uma regra de permissão para a porta 2222, o pacote correspondeu à regra de prioridade 200 e foi descartado.

## 3. Contadores da regra de bloqueio depois dos testes

Após os testes iniciais, obtive os seguintes contadores através do `dump-flows`:

```text
cookie=0x0, duration=73.186s, table=0, n_packets=2, n_bytes=148, priority=200,ip,nw_src=10.0.0.1,nw_dst=10.0.0.3 actions=drop
```

A regra de bloqueio descartou dois pacotes, correspondentes a 148 bytes, resultantes da tentativa de ligação TCP à porta 2222.

### Abertura temporária da porta 2222

Para permitir temporariamente o acesso à porta 2222, criei o ficheiro `regras/c_timeout_s1.flows`:

```text
priority=400,tcp,nw_src=10.0.0.1,nw_dst=10.0.0.3,tp_dst=2222,hard_timeout=30,actions=normal
```

A prioridade 400 permite que esta regra prevaleça sobre a regra de bloqueio.

Após instalar a regra, consegui estabelecer a ligação:

```text
mininet> h1 nc -zv -w 2 10.0.0.3 2222
Connection to 10.0.0.3 2222 port [tcp/*] succeeded!
```

A regra temporária apresentou os seguintes contadores:

```text
cookie=0x0, duration=5.310s, table=0, n_packets=4, n_bytes=272, hard_timeout=30, priority=400,tcp,nw_src=10.0.0.1,nw_dst=10.0.0.3,tp_dst=2222 actions=NORMAL
```

Reiniciei o serviço Netcat em h3, uma vez que este terminou após aceitar a ligação.

Após aguardar 31 segundos, confirmei através do `dump-flows` que a regra temporária tinha sido removida automaticamente e realizei uma nova tentativa de ligação:

```text
mininet> h1 nc -zv -w 2 10.0.0.3 2222
nc: connect to 10.0.0.3 port 2222 (tcp) timed out: Operation now in progress
```

A regra de bloqueio passou a apresentar os seguintes contadores:

```text
cookie=0x0, duration=156.952s, table=0, n_packets=4, n_bytes=296, priority=200,ip,nw_src=10.0.0.1,nw_dst=10.0.0.3 actions=drop
```

Ao contrário do `idle_timeout`, o `hard_timeout` remove a regra após um período fixo de tempo, independentemente do tráfego recebido.

## 4. Porque é que bloquear h1 para h3 não impede as respostas de h3 para h1, e em que situação isso seria um problema de segurança?

A regra de bloqueio é unidirecional, uma vez que especifica o endereço IP de origem de h1 (`10.0.0.1`) e o endereço IP de destino de h3 (`10.0.0.3`).

Os pacotes enviados de h3 para h1 possuem os endereços de origem e destino invertidos, pelo que não correspondem à regra de bloqueio e são permitidos pela regra de prioridade 10.

Isto seria um problema de segurança caso h3 estivesse comprometido, uma vez que poderia enviar tráfego não solicitado para h1, sem que a firewall distinguisse esse tráfego das respostas a ligações legítimas.

A firewall implementada é stateless, ou seja, não mantém informação sobre o estado das ligações. Uma firewall stateful permitiria distinguir as respostas pertencentes a ligações estabelecidas de novas ligações não autorizadas.

# Parte D - Várias tabelas e table-miss

## 1. Ficheiros das duas tabelas e dump-flows de s1 com os contadores por tabela

Separei as regras de controlo de acesso e de encaminhamento em duas tabelas OpenFlow.

**Tabela 0 - Controlo de acesso (ACL)**

Ficheiro `regras/d_s1_table0.flows`:

```text
# Permitir ARP
table=0,priority=300,arp,actions=goto_table:1

# Permitir ICMP de h1 para h3
table=0,priority=300,icmp,nw_src=10.0.0.1,nw_dst=10.0.0.3,actions=goto_table:1

# Permitir HTTP de h1 para h3
table=0,priority=300,tcp,nw_src=10.0.0.1,nw_dst=10.0.0.3,tp_dst=80,actions=goto_table:1

# Bloquear o restante trafego IP de h1 para h3
table=0,priority=200,ip,nw_src=10.0.0.1,nw_dst=10.0.0.3,actions=drop

# Permitir o restante trafego da rede
table=0,priority=10,actions=goto_table:1
```

**Tabela 1 - Encaminhamento por MAC**

Ficheiro `regras/d_s1_table1.flows`:

```text
# Encaminhamento ARP
table=1,priority=200,arp,actions=flood

# Encaminhamento por MAC de destino
table=1,priority=100,dl_dst=00:00:00:00:00:01,actions=output:1
table=1,priority=100,dl_dst=00:00:00:00:00:02,actions=output:2
table=1,priority=100,dl_dst=00:00:00:00:00:03,actions=output:3
table=1,priority=100,dl_dst=00:00:00:00:00:04,actions=output:3

# Regra por omissao
table=1,priority=0,actions=drop
```

Em s2, mantive a regra de encaminhamento normal da Parte C.

Após instalar as regras, repeti os testes da firewall:

| Teste                  | Resultado                      |
| ---------------------- | ------------------------------ |
| Ping de h1 para h3     | 0% de perda de pacotes         |
| HTTP de h1 para h3     | Ligação bem-sucedida           |
| TCP 2222 de h1 para h3 | Timeout                        |
| Pingall                | 0% de perda de pacotes (12/12) |

Os resultados confirmam que a política de segurança se manteve após a separação das regras em duas tabelas.

**Table-miss**

Substituí a regra de prioridade 0 da tabela 1 pela regra presente no ficheiro `regras/d_table_miss.flows`:

```text
table=1,priority=0,actions=CONTROLLER:65535
```

Para testar esta regra, adicionei uma entrada ARP estática correspondente a um endereço IP e MAC inexistentes:

```bash
h1 arp -s 10.0.0.9 00:00:00:00:00:09
h1 ping -c 3 10.0.0.9
```

**Saída final do dump-flows de s1:**

```text
cookie=0x0, duration=99.117s, table=0, n_packets=19, n_bytes=798, priority=300,arp actions=goto_table:1
cookie=0x0, duration=99.116s, table=0, n_packets=5, n_bytes=490, priority=300,icmp,nw_src=10.0.0.1,nw_dst=10.0.0.3 actions=goto_table:1
cookie=0x0, duration=99.116s, table=0, n_packets=6, n_bytes=476, priority=300,tcp,nw_src=10.0.0.1,nw_dst=10.0.0.3,tp_dst=80 actions=goto_table:1
cookie=0x0, duration=99.116s, table=0, n_packets=2, n_bytes=148, priority=200,ip,nw_src=10.0.0.1,nw_dst=10.0.0.3 actions=drop
cookie=0x0, duration=99.116s, table=0, n_packets=30, n_bytes=3255, priority=10 actions=goto_table:1
cookie=0x0, duration=95.157s, table=1, n_packets=19, n_bytes=798, priority=200,arp actions=FLOOD
cookie=0x0, duration=95.156s, table=1, n_packets=15, n_bytes=1785, priority=100,dl_dst=00:00:00:00:00:01 actions=output:"s1-eth1"
cookie=0x0, duration=95.156s, table=1, n_packets=6, n_bytes=588, priority=100,dl_dst=00:00:00:00:00:02 actions=output:"s1-eth2"
cookie=0x0, duration=95.156s, table=1, n_packets=13, n_bytes=1162, priority=100,dl_dst=00:00:00:00:00:03 actions=output:"s1-eth3"
cookie=0x0, duration=95.155s, table=1, n_packets=4, n_bytes=392, priority=100,dl_dst=00:00:00:00:00:04 actions=output:"s1-eth3"
cookie=0x0, duration=24.251s, table=1, n_packets=3, n_bytes=294, priority=0 actions=CONTROLLER:65535
```

Através dos contadores, verifiquei que a tabela 0 processou 62 pacotes, dos quais dois foram descartados pela regra de bloqueio. Os restantes 60 passaram para a tabela 1.

A regra table-miss contabilizou três pacotes, correspondentes a 294 bytes. Estes pacotes não corresponderam a nenhuma regra de encaminhamento por MAC.

A ação `CONTROLLER:65535` permite enviar estes pacotes completos ao controlador através de mensagens `PACKET_IN`. Como não existe um controlador ligado, os pacotes não foram encaminhados e o ping apresentou 100% de perda.

## 2. Saída do ofproto/trace de um pacote que atravessa as duas tabelas

Simulei um pacote TCP de h1 para h3, com destino à porta 80:

```bash
sh ovs-appctl ofproto/trace s1 in_port=1,tcp,dl_src=00:00:00:00:00:01,dl_dst=00:00:00:00:00:03,nw_src=10.0.0.1,nw_dst=10.0.0.3,tp_dst=80
```

**Resultado:**

```text
Flow: tcp,in_port=1,vlan_tci=0x0000,dl_src=00:00:00:00:00:01,dl_dst=00:00:00:00:00:03,nw_src=10.0.0.1,nw_dst=10.0.0.3,nw_tos=0,nw_ecn=0,nw_ttl=0,tp_src=0,tp_dst=80,tcp_flags=0

bridge("s1")
------------
 0. tcp,nw_src=10.0.0.1,nw_dst=10.0.0.3,tp_dst=80, priority 300
    goto_table:1
 1. dl_dst=00:00:00:00:00:03, priority 100
    output:3

Final flow: unchanged
Megaflow: recirc_id=0,eth,tcp,in_port=1,dl_dst=00:00:00:00:00:03,nw_src=10.0.0.1,nw_dst=10.0.0.3,nw_frag=no,tp_dst=80
Datapath actions: 4
```

Na tabela 0, o pacote correspondeu à regra de prioridade 300 que permite o tráfego HTTP, passando para a tabela 1 através de `goto_table:1`.

Na tabela 1, correspondeu à regra de prioridade 100 associada ao endereço MAC de h3, sendo encaminhado pela porta 3 de s1, que estabelece a ligação com s2.

Testei também um pacote TCP com destino à porta 2222, tendo obtido:

```text
bridge("s1")
------------
 0. ip,nw_src=10.0.0.1,nw_dst=10.0.0.3, priority 200
    drop
```

Este pacote foi descartado na tabela 0, sem chegar à tabela 1.

## 3. Uma vantagem de separar ACL e encaminhamento em tabelas diferentes quando a política de segurança muda com frequência

A separação permite alterar as regras de segurança independentemente das regras de encaminhamento.

Quando é necessário permitir ou bloquear um novo serviço, basta modificar as regras da tabela 0, sem alterar as regras de encaminhamento presentes na tabela 1.

Desta forma, a manutenção da rede torna-se mais simples, reduzindo a possibilidade de introduzir erros no encaminhamento durante alterações à política de segurança.

# Desafios

Usei a topologia das partes A a D e mantive em `s2` a regra de encaminhamento normal de [desafios_s2.flows](./regras/desafios_s2.flows). Em `s1`, substitui as regras antes de cada ensaio.

## Nivel 1 - Timeouts na prática

[Regras de s1](./regras/n1_s1.flows) - [Output](./desafios/resultados/nivel1.txt)

Configurei uma regra de prioridade 200 com `idle_timeout=5` para encaminhar os pedidos ICMP Echo de `h1` para `h3`. Instalei uma segunda regra com o mesmo critério e prioridade 100 para descartar esses pedidos quando a primeira expirasse. Reinstalei as regras antes de cada teste.

### Intervalo de 2 segundos

```text
h1 ping -n -i 2 -c 3 -W 1 10.0.0.3
3 packets transmitted, 3 received, 0% packet loss, time 4021ms
```

Recebi as três respostas. Cada pedido chegou antes de decorrerem cinco segundos de inatividade e reiniciou a contagem. No momento do `dump-flows`, a regra temporária continuava ativa e o contador de descarte estava a zero. O contador da regra temporária indicava dois pacotes, embora o ping já tivesse registado três respostas.

### Intervalo de 7 segundos

```text
h1 ping -n -i 7 -c 3 -W 1 10.0.0.3
64 bytes from 10.0.0.3: icmp_seq=1 ttl=64 time=0.038 ms
3 packets transmitted, 1 received, 66.6667% packet loss, time 14252ms
```

Recebi apenas a primeira resposta. A regra temporária expirou antes do segundo pedido. Confirmei no `dump-flows` que a regra de prioridade 200 tinha desaparecido e que a de prioridade 100 tinha descartado os dois pedidos seguintes, num total de 196 bytes.

## Nivel 2- Espelhamento para IDS

[Regras de s1](regras/n2_s1.flows) - [Captura em h2](desafios/resultados/ids.pcap) - [Saídas completas](desafios/resultados/nivel2.txt)

Configurei a seguinte regra em s1 para copiar para h2 o tráfego IPv4 enviado de h1 para h3.

```text
priority=200,in_port=1,ip,nw_src=10.0.0.1,nw_dst=10.0.0.3,actions=output:3,output:2
```

A porta 3 encaminha os pacotes para s2, em direção a h3. A porta 2 entrega uma cópia a h2. Enquanto executava o ping em h1, capturei os pedidos ICMP com `tcpdump` na interface `h2-eth0`.

```text
3 packets captured
3 packets received by filter
0 packets dropped by kernel
```

Em h2 observei os três pedidos ICMP Echo com o identificador 3013 e os números de sequência 1, 2 e 3. As cópias conservaram o IP de destino `10.0.0.3` e o MAC de destino `00:00:00:00:00:03`, ambos de h3. A regra de espelhamento contabilizou três pacotes e 294 bytes. Em h1 recebi as três respostas, sem perda de pacotes.

### Nível 3 - IP virtual

[Regras de s1](regras/n3_s1.flows) · [Saídas completas](desafios/resultados/nivel3.txt)

Em h1, associei o IP virtual `10.0.0.100` ao MAC `00:00:00:00:00:64` através de uma entrada ARP estática. Em s1, usei `set_field` para reescrever os endereços nos dois sentidos da ligação HTTP.

| Sentido        | Alteração em s1                                           | Pacotes | Bytes |
| -------------- | --------------------------------------------------------- | ------: | ----: |
| Pedido de h1   | Substituí o IP e o MAC de destino pelos de h3             |       6 |   478 |
| Resposta de h3 | Substituí o IP e o MAC de origem pelos endereços virtuais |       6 |   609 |

Executei o pedido em h1 e obtive a seguinte resposta, aqui apresentada em excerto.

```text
h1 curl --noproxy '*' -fsSi --max-time 5 http://10.0.0.100/
HTTP/1.0 200 OK
Server: SimpleHTTP/0.6 Python/3.8.10
Content-type: text/html
Content-Length: 20

Resposta HTTP de h3
```

O cliente recebeu a página de h3 através do IP virtual. Confirmei pelos contadores que as duas regras de reescrita foram utilizadas e removi a entrada ARP estática no fim do teste.
