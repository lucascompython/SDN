# Parte A – Anatomia de uma regra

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
