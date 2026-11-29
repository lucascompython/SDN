# Trabalho SDN Lucas Linhares

## Parte A

### 1. Saida de `net`

```mininet
mininet> net
h1 h1-eth0:s1-eth1
h2 h2-eth0:s1-eth2
h3 h3-eth0:s1-eth3
s1 lo:  s1-eth1:h1-eth0 s1-eth2:h2-eth0 s1-eth3:h3-eth0
c0
```

```sh
                  +----------------+
                  | Controlador c0 |
                  +----------------+
                          :
                          : OpenFlow
                          :
                  +----------------+
                  |   Switch s1    |
                  +----------------+
                   /      |       \
              eth1       eth2      eth3
                /         |         \
             eth0        eth0       eth0
              /           |           \
        +----------+ +----------+ +----------+
        |    h1    | |    h2    | |    h3    |
        | 10.0.0.1 | | 10.0.0.2 | | 10.0.0.3 |
        +----------+ +----------+ +----------+
```

### 2. Comparação do RTT do pings

| Pacote ICMP | RTT     |
| ----------- | ------- |
| Primeiro    | 0.465ms |
| Segundo     | 0.103ms |
| Terceiro    | 0.123ms |
| Media       | 0.230ms |

O primeiro ping apresentou um RTT aproximadamento quatro vezes superior ao dos seguintes.

Com o encaminhamento reativo, quando o switch recebe um pacote para o qual ainda não possui uma regra de encaminhamento, ele comunica com o controlador (`PACKET_IN`). O controlador determina o caminho de encaminhamento e envia uma regra de encaminhamento para o switch (`FLOW_MOD`).

### 3. Débito medido `iperf`

```mininet
mininet> iperf h1 h2
*** Iperf: testing TCP bandwidth between h1 and h2
*** Results: ['27.7 Gbits/sec', '27.8 Gbits/sec']
```

| Medição  | Débito TCP     |
| -------- | -------------- |
| Primeiro | 27.7 Gbits/sec |
| Segundo  | 27.8 Gbits/sec |

O Mininet utiliza interfaces virtuais e todos os dispositvos da topologia são executados na mesma máquina.
Como os pacotes são encaminhados por software, sem atravessarem interfaces físicas e não foi configurado um limite de laruga de banda, o débito depende principalmente da capacidadade de processamento da máquina.

### 4. Comportamento `pingall` depois de `link s1 h1 down`

```mininet
mininet> link s1 h1 down
mininet> iperf h1 h2
*** Iperf: testing TCP bandwidth between h1 and h2
*** Results: ['31.1 Gbits/sec', '31.2 Gbits/sec']
mininet> link s1 h1 down
mininet> pingall
*** Ping: testing ping reachability
h1 -> X X
h2 -> X h3
h3 -> X h2
*** Results: 66% dropped (2/6 received)
```

Ao executar `pingall` após o link `s1 h1` ser desligado, `h1` fica isolado da rede e não consegue alcançar `h2` ou `h3`. Os hosts `h2` e `h3` continuam conectados, mas não conseguem alcançar `h1`.

## Parte B

### 1. Topologia

```
                    +------+
                    |  c0  |
                    +------+
                     :    :
             .........    .........
             :                    :
         +------+             +------+
         |  s1  |=============|  s2  |
         +------+     WAN     +------+
          /    \               /    \
         /      \             /      \
      +----+  +----+       +----+  +----+
      | a1 |  | a2 |       | b1 |  | b2 |
      +----+  +----+       +----+  +----+

           Site A               Site B
```

### 2. Validação do modelo

Antes da execução dos testes, previmos um RTT de aproximadamente 40 ms, uma vez que cada pacote atravessa a ligação WAN duas vezes (ida e volta), e um débito TCP próximo de 10 Mbit/s.
Após a execução do script dois_sites.py, obtivemos os seguintes resultados:

| Parâmetro | Valor previsto | Valor obtido   |
| --------- | -------------- | -------------- |
| RTT       | 40.0 ms        | 40.547 ms      |
| Débito    | 10.0 Mbits/sec | 9.48 Mbits/sec |

### 3. Automatização da experiência

Desenvolvi o script [medir.py](./experiencias/medir.py), que importa a topologia definida em [dois_site.py](./topologias/dois_sites.py) e executa uma série de testes de desempenho, variando os parâmetros de largura de banda, atraso e perda de pacotes. O script gera um arquivo CSV com os resultados obtidos.

Em vez de executar as 27 combinações possíveis, optei por realizar sete experiências, alterando apenas um parâmetro de cada vez em relação à configuração de referência (10 Mbit/s, 20 ms de atraso e 0% de perda).

| BW (Mbit/s) | Delay (ms) | Loss (%) | RTT médio (ms) | Perda ping (%) | Débito servidor (Mbit/s) | Débito cliente (Mbit/s) |
| ----------- | ---------- | -------- | -------------- | -------------- | ------------------------ | ----------------------- |
| 10          | 20         | 0        | 40.78          | 0.0            | 9.37                     | 11.3                    |
| 1           | 20         | 0        | 40.51          | 0.0            | 0.957                    | 1.99                    |
| 100         | 20         | 0        | 40.614         | 0.0            | 93.4                     | 101.0                   |
| 10          | 5          | 0        | 10.467         | 0.0            | 9.3                      | 11.1                    |
| 10          | 50         | 0        | 100.585        | 0.0            | 9.4                      | 11.2                    |
| 10          | 20         | 1        | 40.591         | 0.0            | 4.21                     | 4.77                    |
| 10          | 20         | 5        | 40.593         | 0.0            | 1.41                     | 1.75                    |

### 4. Análise dos resultados

#### 4.1 Como varia o débito TCP com a perda?

Mantendo a largura de banda em 10 Mbit/s e o atraso em 20 ms, verificámos que o débito TCP diminui significativamente com o aumento da perda de pacotes.

![grafico de perdas](./imgs/perdas.png)

| Perda configurada | Débito TCP  | Reducção do débito |
| ----------------- | ----------- | ------------------ |
| 0%                | 9.37 Mbit/s | 0%                 |
| 1%                | 4.21 Mbit/s | 55.1%              |
| 5%                | 1.41 Mbit/s | 85%                |

O TCP interpreta a perda de pacotes como um possível sinal de congestionamento, reduzindo a sua janela de congestionamento e, consequentemente, a quantidade de dados que pode enviar sem receber confirmação. Além disso, necessita de retransmitir os dados perdidos, reduzindo o débito útil da comunicação.

#### 4.2 Como varia o débito TCP com o atraso, mantendo a largura de banda?

Mantendo a largura de banda em 10 Mbit/s e a perda em 0%, obtivemos os seguintes resultados:

![grafico atraso](./imgs/atraso.png)

| Atraso configurado | RTT médio  | Débito TCP  |
| ------------------ | ---------- | ----------- |
| 5 ms               | 10.467 ms  | 9.3 Mbit/s  |
| 20 ms              | 40.78 ms   | 9.37 Mbit/s |
| 50 ms              | 100.585 ms | 9.4 Mbit/s  |

Verificámos que o RTT aumenta proporcionalmente ao atraso configurado, correspondendo aproximadamente ao dobro deste.

No entanto, o débito TCP manteve-se praticamente constante, entre 9,30 e 9,40 Mbit/s. Isto acontece porque, na ausência de perdas e com uma janela TCP suficientemente grande, o TCP consegue manter a ligação ocupada, mesmo quando os reconhecimentos (ACKs) demoram mais tempo a chegar ao emissor.

Assim, nas condições testadas, o aumento do atraso não provocou uma redução significativa do débito TCP.

#### 4.3 Impacto da largura de banda

Mantendo o atraso em 20 ms e a perda em 0%, verificámos que o débito TCP acompanha aproximadamente a largura de banda configurada.

| Largura de banda | Débito TCP   |
| ---------------- | ------------ |
| 1 Mbit/s         | 0.957 Mbit/s |
| 10 Mbit/s        | 9.37 Mbit/s  |
| 100 Mbit/s       | 93.4 Mbit/s  |

O débito medido corresponde a aproximadamente 93% a 96% da largura de banda configurada, enquanto o RTT se manteve próximo dos 40 ms.

Concluímos que, nas condições testadas, a largura de banda limita diretamente o débito máximo da comunicação, a perda de pacotes reduz significativamente o desempenho do TCP e o atraso afeta principalmente o RTT.

## Parte C

### 1. Porque falha o `pingall` em C1? Que política segue o switch quando não tem regras nem controlador?

```mininet
mininet> pingall
*** Ping: testing ping reachability
h1 -> X X
h2 -> X X
h3 -> X X
*** Results: 100% dropped (0/6 received)
```

O pingall falha porque o switch OpenFlow não possui regras na sua tabela de fluxos nem um controlador responsável pela sua instalação. Assim, o switch não sabe como encaminhar os pacotes recebidos.

### 2. As regras que instalaram em C2 e output do dump-flows com os contadores.

```mininet
sh ovs-ofctl add-flow s1 in_port=1,actions=output:2
sh ovs-ofctl add-flow s1 in_port=2,actions=output:1
```

Estas regras permitem a comunicação entre `h1` e `h2`, mantendo `h3` isolado:

```mininet
mininet> pingall
*** Ping: testing ping reachability
h1 -> h2 X
h2 -> h1 X
h3 -> X X
*** Results: 66% dropped (2/6 received)
```

Depois, removi as regras anteriores e instalei uma única regra com a ação `NORMAL`:

```mininet
mininet> sh ovs-ofctl del-flows s1
mininet> sh ovs-ofctl add-flow s1 actions=normal
```

Resultado do `pingall` e do `dump-flows`:

```mininet
mininet> pingall
*** Ping: testing ping reachability
h1 -> h2 h3
h2 -> h1 h3
h3 -> h1 h2
*** Results: 0% dropped (6/6 received)
mininet> sh ovs-ofctl dump-flows s1
 cookie=0x0, duration=9.009s, table=0, n_packets=20, n_bytes=1512, actions=NORMAL
```

Na primeira abordagem, definindo explicitamente as portas de entrada e saída dos pacotes, permite apenas a comunicação entre h1 e h2. Na segunda abordagem, a ação NORMAL permite que o Open vSwitch funcione como um switch Ethernet tradicional, aprendendo automaticamente os endereços MAC e permitindo a comunicação entre todos os hosts.

### 3. Em C3, a sequência de mensagens OpenFlow que aparece no Wireshark quando o h1 faz o primeiro ping (procurem PACKET_IN e FLOW_MOD ), e as regras que o controlador instalou.

Iniciei o controlador Ryu com a aplicação `simple_switch_13` e configurei o Mininet para utilizar um controlador remoto através do protocolo OpenFlow 1.3.

#### 3.1 Tabela de fluxos antes do primeiro ping

Antes de realizar qualquer comunicação entre os hosts, executei o comando `sh ovs-ofctl -O OpenFlow13 dump-flows s1` e obtive o seguinte output:

```mininet
cookie=0x0, duration=10.370s, table=0, n_packets=0, n_bytes=0, priority=0 actions=CONTROLLER:65535
```

Inicialmente, existe apenas uma regra de prioridade 0, denominada table-miss, que determina que os pacotes que não correspondem a nenhuma outra regra sejam enviados para o controlador.

#### 3.2 Sequência de mensagens OpenFlow

Após executar o comando `h1 ping -c 3 h2`, analisei a captura de tráfego no Wireshark utilizando o filtro `openflow_v4`.

Identifiquei a seguinte sequência de mensagens OpenFlow durante a primeira comunicação entre `h1` e `h2`:

![Wireshark OpenFlow Sequence](./imgs/wireshark.png)

| Nº do pacote | Mensagem OpenFlow | Descrição                                                       |
| ------------ | ----------------- | --------------------------------------------------------------- |
| 39           | PACKET_IN         | O switch envia o pedido ARP de h1 ao controlador                |
| 40           | PACKET_OUT        | O controlador indica ao switch que deve difundir o pedido ARP   |
| 42           | PACKET_IN         | O switch envia a resposta ARP de h2 ao controlador              |
| 43           | FLOW_MOD          | O controlador instala uma regra de encaminhamento de h2 para h1 |
| 45           | PACKET_OUT        | O controlador encaminha a resposta ARP para h1                  |
| 47           | PACKET_IN         | O primeiro pedido ICMP de h1 é enviado ao controlador           |
| 48           | FLOW_MOD          | O controlador instala uma regra de encaminhamento de h1 para h2 |
| 50           | PACKET_OUT        | O controlador encaminha o pedido ICMP para h2                   |

![grafico da sequencia](./imgs/sequencia_openflow.svg)

#### 3.3 Resultados do primeiro ping

```mininet
64 bytes from 10.0.0.2: icmp_seq=1 ttl=64 time=9.24 ms
64 bytes from 10.0.0.2: icmp_seq=2 ttl=64 time=0.275 ms
64 bytes from 10.0.0.2: icmp_seq=3 ttl=64 time=0.079 ms
```

O primeiro ping apresentou um RTT significativamente superior ao dos seguintes, devido à resolução ARP e à necessidade de comunicar com o controlador para instalar as regras de encaminhamento.

#### 3.4 Regras instaladas pelo controlador

Após o primeiro teste de ping, executei novamente o comando `sh ovs-ofctl -O OpenFlow13 dump-flows s1` e obtive o seguinte output:

```mininet
cookie=0x0, duration=6.335s, table=0, n_packets=4, n_bytes=336, priority=1,in_port="s1-eth2",dl_src=00:00:00:00:00:02,dl_dst=00:00:00:00:00:01 actions=output:"s1-eth1"

cookie=0x0, duration=6.330s, table=0, n_packets=3, n_bytes=238, priority=1,in_port="s1-eth1",dl_src=00:00:00:00:00:01,dl_dst=00:00:00:00:00:02 actions=output:"s1-eth2"

cookie=0x0, duration=23.017s, table=0, n_packets=3, n_bytes=182, priority=0 actions=CONTROLLER:65535
```

O controlador instalou duas novas regras de prioridade 1, permitindo a comunicação entre `h1` e `h2`.

Depois, executei `pingall` para testar a conectividade entre todos os hosts, e obtive o seguinte resultado:

```mininet
mininet> pingall
*** Ping: testing ping reachability
h1 -> h2 h3
h2 -> h1 h3
h3 -> h1 h2
*** Results: 0% dropped (6/6 received)
```

## Desafio - Firewall à mão

### Implementação

O objetivo consiste em permitir apenas a comunicação ICMP e HTTP entre os hosts `h1` e `h2`, bloqueando o restante tráfego.

Para implementar esta política, instalei nove regras:

- Duas regras ARP, necessárias para a resolução dos endereços MAC.
- Duas regras ICMP, permitindo a comunicação em ambos os sentidos.
- Quatro regras TCP, permitindo pedidos e respostas associados à porta 80.
- Uma regra de descarte para todo o restante tráfego.

As regras de permissão possuem prioridade 100, enquanto a regra de descarte possui prioridade 0, implementando uma política de _default deny_.

### Validação da comunicação ICMP

Output de `pingall`:

```mininet
mininet> pingall
*** Ping: testing ping reachability
h1 -> h2 X
h2 -> h1 X
h3 -> X X
*** Results: 66% dropped (2/6 received)
```

O resultado confirma que apenas os hosts `h1` e `h2` conseguem comunicar entre si através de ICMP, mantendo o host `h3` isolado.

### Validação da comunicação HTTP

Iniciei um servidor HTTP no host h2, utilizando a porta 80.

```mininet
h2 python3 -m http.server 80 >/tmp/h2-http.log 2>&1 &
```

Ao realizar um pedido HTTP a partir de h1, obtive uma resposta bem-sucedida:

```mininet
mininet> h1 curl -I --max-time 5 http://10.0.0.2
HTTP/1.0 200 OK
Server: SimpleHTTP/0.6 Python/3.8.10
Date: Sat, 05 Dec 2026 18:24:12 GMT
Content-type: text/html; charset=iso8859-1
Content-Length: 1150
```

Ao tentar aceder ao mesmo servidor a partir de h3, a comunicação falhou:

```mininet
mininet> h3 curl -I --max-time 5 http://10.0.0.2
curl: (7) Failed to connect to 10.0.0.2 port 80: No route to host
```

### Validação do bloqueio de outras portas TCP

Para confirmar que a firewall não permite todo o tráfego TCP entre h1 e h2, iniciei um segundo servidor HTTP na porta 8080.

```mininet
h2 python3 -m http.server 8080 >/tmp/h2-http8080.log 2>&1 &
```

Confirmei que ambos os servidores estavam ativos:

```mininet
mininet> h2 ss -ltn
State    Recv-Q   Send-Q     Local Address:Port     Peer Address:Port
LISTEN   0        5                0.0.0.0:8080          0.0.0.0:*
LISTEN   0        5                0.0.0.0:80            0.0.0.0:*
```

Ao tentar aceder ao servidor na porta 8080, obtive o seguinte resultado:

```mininet
mininet> h1 curl -I --max-time 5 http://10.0.0.2:8080
curl: (28) Connection timed out after 5001 milliseconds
```

Apesar de o servidor estar ativo, não foi possível estabelecer a comunicação, uma vez que a porta 8080 não está contemplada nas regras de permissão da firewall.

### Tabela de fluxos e contadores

```mininet
sh ovs-ofctl -O OpenFlow13 dump-flows s1
```

| Prioridade | Protocolo | Origem   | Destino  | Condição adicional | Ação     | Pacotes | Bytes   |
| ---------- | --------- | -------- | -------- | ------------------ | -------- | ------- | ------- |
| 100        | ARP       | h1       | h2       | -                  | output:2 | 5       | 210     |
| 100        | ARP       | h2       | h1       | -                  | output:1 | 5       | 210     |
| 100        | ICMP      | h1       | h2       | -                  | output:2 | 2       | 196     |
| 100        | ICMP      | h2       | h1       | -                  | output:1 | 2       | 196     |
| 100        | TCP       | h1       | h2       | tp_dst=80          | output:2 | 1       | 477     |
| 100        | TCP       | h2       | h1       | tp_dst=80          | output:1 | 0       | 0       |
| 100        | TCP       | h2       | h1       | tp_src=80          | output:1 | 4       | 432     |
| 100        | TCP       | h1       | h2       | tp_src=80          | output:2 | 0       | 0       |
| 0          | Todos     | Qualquer | Qualquer | -                  | drop     | 477     | 6904540 |

### Conclusão

Os resultados demonstram que é possível implementar uma firewall através de regras OpenFlow, sem recorrer a um controlador externo.

A firewall realiza filtragem de tráfego considerando os endereços IP, as portas do switch, os protocolos e as portas TCP. Trata-se de uma firewall stateless, uma vez que cada pacote é analisado individualmente, sem manter informação sobre o estado das ligações.

A identificação do tráfego HTTP é efetuada através da porta TCP 80, não sendo realizada uma análise do conteúdo do protocolo aplicacional.
