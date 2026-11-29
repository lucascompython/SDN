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

![grafico de perdas](./graphs/perdas.png)

| Perda configurada | Débito TCP  | Reducção do débito |
| ----------------- | ----------- | ------------------ |
| 0%                | 9.37 Mbit/s | 0%                 |
| 1%                | 4.21 Mbit/s | 55.1%              |
| 5%                | 1.41 Mbit/s | 85%                |

O TCP interpreta a perda de pacotes como um possível sinal de congestionamento, reduzindo a sua janela de congestionamento e, consequentemente, a quantidade de dados que pode enviar sem receber confirmação. Além disso, necessita de retransmitir os dados perdidos, reduzindo o débito útil da comunicação.

#### 4.2 Como varia o débito TCP com o atraso, mantendo a largura de banda?

Mantendo a largura de banda em 10 Mbit/s e a perda em 0%, obtivemos os seguintes resultados:

![grafico atraso](./graphs/atraso.png)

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
