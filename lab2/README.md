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
