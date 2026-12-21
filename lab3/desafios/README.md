# Desafios

Executei os três desafios na VM Mininet com OpenFlow 1.3 e o Ryu na porta 6653. Mantive os hosts h1 e h2 em s1, h3 e h4 em s2 e a ligação entre as portas 3 dos dois switches. No último ensaio acrescentei uma segunda ligação entre as portas 4.

| Desafio                  | Resultado observado                                                                         |
| ------------------------ | ------------------------------------------------------------------------------------------- |
| Recarga da ACL           | Troquei a origem bloqueada e repus a política inicial sem reiniciar o Ryu.                  |
| Aprendizagem por destino | Passei de 20 para 5 regras aprendidas. Registei 16 decisões de FLOOD para IPv4.             |
| Fast failover            | Confirmei a sequência de portas 3 → 4 → 3 em ambos os switches, com 2/2 respostas por fase. |

## 1. Recarga da ACL sem reiniciar o controlador

Em [acl.py](acl.py), verifico o conteúdo de `firewall.json` a cada segundo. Valido a nova política antes de a aplicar. Alterno entre dois cookies para distinguir as regras de bloqueio da tabela 0. Envio os novos bloqueios, uma barreira OpenFlow e um `OFPFC_DELETE` com o cookie anterior e `cookie_mask=0xffffffffffffffff`. A máscara exige correspondência em todos os bits. A remoção fica limitada à geração anterior da ACL, preservando a passagem para a tabela 1 e as regras de aprendizagem.

No [log do Ryu](resultados/acl.log) identifiquei um arranque e duas atualizações.

```text
ACL inicial cookie=0xac100001 regras=2
ACL atualizada cookie=0xac100002 regras=2
ACL atualizada cookie=0xac100001 regras=2
```

Enviei dois pedidos ICMP de cada origem para h4 em cada fase. A tabela apresenta as respostas recebidas e os contadores da regra ICMP ativa.

| Política         | Origem bloqueada | h1 → h4 | h2 → h4 | Descartes em s1 | Descartes em s2 |
| ---------------- | ---------------- | ------: | ------: | --------------: | --------------: |
| Original         | h2               |     2/2 |     0/2 |               2 |               0 |
| Alternativa      | h1               |     0/2 |     2/2 |               2 |               0 |
| Original reposta | h2               |     2/2 |     0/2 |               2 |               0 |

Quando passei a bloquear h1, h2 recuperou imediatamente a conectividade no teste seguinte. Na Parte C, a regra antiga tinha continuado a bloquear h2. Aqui confirmei nas [tabelas de fluxos](resultados/acl.txt) que só existia uma regra ICMP por switch em cada fase. Cada bloqueio contabilizou 196 bytes em s1. A regra TCP de h1 para h3 na porta 22 manteve-se instalada nas três fases. Neste ensaio testei a conectividade por ICMP.

## 2. Aprendizagem apenas pelo MAC de destino

Executei `pingall` em duas redes iniciadas de raiz. Em [referencia.py](referencia.py) usei os critérios da Parte B. Em [destino.py](destino.py) usei apenas `OFPMatch(eth_dst=eth.dst)`. Contei as entradas de prioridade 1 em cada switch, excluindo a regra _table-miss_.

| Switch    | Porta de entrada, MAC de origem e destino | Apenas MAC de destino | Regras poupadas | Redução |
| --------- | ----------------------------------------: | --------------------: | --------------: | ------: |
| s1        |                                        10 |                     2 |               8 |     80% |
| s2        |                                        10 |                     3 |               7 |     70% |
| **Total** |                                    **20** |                 **5** |          **15** | **75%** |

Obtive 12/12 respostas nas duas execuções. Na [referência](resultados/referencia.txt), cada switch encaminhou cinco pares em dois sentidos. Na [versão por destino](resultados/destino.txt), s1 tinha regras para h1 e h2, enquanto s2 tinha regras para h1, h2 e h3. Nenhum tinha uma regra para h4 no momento da consulta.

### Porque surgiram apenas cinco regras?

Se cada switch tivesse instalado uma regra para cada um dos quatro destinos, teria contado oito regras. Uma regra por destino pode, porém, encaminhar tramas de uma origem que o controlador ainda não conhece. Se uma resposta de h4 para h1 encontrar uma regra para h1, o switch encaminha-a sem gerar um PACKET_IN. O Ryu perde essa oportunidade de associar h4 à porta de entrada.

Observei o efeito no [log por destino](resultados/destino.log). Mesmo com o endereço unicast de h4 no cabeçalho, os dois switches receberam instruções para inundar a rede.

```text
PACKET_IN dpid=1 in=1 src=00:00:00:00:00:01 dst=00:00:00:00:00:04 type=0x0800 out=FLOOD
PACKET_IN dpid=2 in=3 src=00:00:00:00:00:01 dst=00:00:00:00:00:04 type=0x0800 out=FLOOD
```

Contei as linhas de decisão da aplicação nos dois logs. Cada linha corresponde a uma decisão num switch. A mesma trama pode originar uma decisão em cada um.

| Indicador          | [Referência](resultados/referencia.log) | [Apenas destino](resultados/destino.log) |
| ------------------ | --------------------------------------: | ---------------------------------------: |
| Decisões PACKET_IN |                                      32 |                                       33 |
| FLOOD de ARP       |                                      12 |                                       12 |
| FLOOD de IPv4      |                                       0 |                                       16 |

Poupei 15 regras, mas aumentei o tráfego enviado para portas desnecessárias. A redução de 75% depende da sequência de aprendizagem deste ensaio. Se um host mudar de porta, o mesmo mecanismo pode atrasar a atualização da sua localização. Uma regra muito utilizada pode continuar ativa mesmo com `idle_timeout=30`.

## 3. Proteção da ligação s1–s2 com fast failover

Em [redundancia.py](redundancia.py), instalei o grupo 10 do tipo `OFPGT_FF` nos dois switches. O primeiro bucket vigia e utiliza a porta 3. O segundo vigia e utiliza a porta 4. O switch escolhe localmente o primeiro bucket disponível. Para evitar ciclos, as tramas recebidas de uma ligação entre switches não voltam a entrar no grupo.

```text
group_id=10,type=ff,bucket=watch_port:3,actions=output:3,bucket=watch_port:4,actions=output:4
```

Configurei entradas ARP estáticas entre h1 e h4 para isolar o tráfego ICMP. Desativei apenas s1-eth3 e s2-eth3 e voltei a ativá-las na última fase. Em cada fase, li os contadores antes e depois de dois pedidos de h1 para h4. Cada par abaixo representa o aumento de pacotes na porta 3 e na porta 4, por esta ordem.

| Estado da ligação principal | s1 [3, 4] | s2 [3, 4] | Respostas | Caminho usado |
| --------------------------- | --------- | --------- | --------: | ------------- |
| Inicial                     | [2, 0]    | [2, 0]    |       2/2 | Principal     |
| Desligada                   | [0, 2]    | [0, 2]    |       2/2 | Reserva       |
| Recuperada                  | [2, 0]    | [2, 0]    |       2/2 | Principal     |

Nos [contadores finais](resultados/redundancia.txt), cada switch registou quatro pacotes e 392 bytes na principal, mais dois pacotes e 196 bytes na reserva. Confirmei a utilização da porta 4 durante a falha e o regresso à porta 3 após a recuperação. Recebi as seis respostas. Como enviei os pedidos depois de cada mudança de estado, o ensaio não mede o tempo de comutação nem permite excluir perdas durante a transição.

## Reprodução

Na VM, fecho a CLI do Mininet e o controlador da experiência anterior. Com a porta 6653 livre e o Open vSwitch ativo, executo os seguintes comandos como utilizador habitual.

```bash
cd ~/SDN/lab3/desafios
bash executar.sh
```

Para repetir um desafio isolado, acrescento o argumento `1`, `2` ou `3`. O script inicia cada aplicação, executa [ensaio.py](ensaio.py) com sudo e guarda as saídas numa pasta própria. A política alterada durante o teste é a cópia dessa pasta. Os [resultados](resultados/) deste relatório correspondem à execução `resultados_20261221_122930_k6mJ`.
