# Balanceador de carga

## Problema e objetivo

Quando vários clientes acedem a um serviço HTTP disponibilizado por um único servidor, este pode tornar-se um ponto de estrangulamento. O objetivo deste projeto é implementar um balanceador de carga através de SDN, distribuindo as ligações TCP de um serviço HTTP por dois servidores, de forma transparente para o cliente.

## Topologia de teste

Pretendo reutilizar a topologia single,3 do Mininet, já utilizada nas experiências do Lab 1, constituída por um cliente, dois servidores HTTP, um switch Open vSwitch e um controlador Ryu externo.

```
                  c0 (Ryu)
                      : OpenFlow 1.3
                     s1
               /      |      \
             h1       h2       h3
          Cliente   HTTP 1   HTTP 2
         10.0.0.1  10.0.0.2  10.0.0.3
```

O cliente acede ao serviço através do endereço IP virtual `10.0.0.100`, na porta TCP 80, sem necessitar de conhecer os endereços dos servidores.

## Funcionamento do controlador

O controlador responderá aos pedidos ARP relativos ao IP virtual e selecionará um servidor para cada nova ligação TCP, utilizando o algoritmo Round Robin. Serão instaladas regras OpenFlow para reescrever os endereços MAC e IP de destino dos pedidos e os endereços de origem das respostas. Cada ligação permanecerá associada ao mesmo servidor até terminar, mantendo o IP virtual visível para o cliente.

## Validação

Pretendo executar um servidor HTTP em cada host (h2 e h3), com respostas que permitam identificar o servidor selecionado. A partir de h1, realizarei vários pedidos ao IP virtual, estabelecendo uma nova ligação TCP por pedido, e verificarei se estes são distribuídos alternadamente pelos dois servidores. Consultarei também as regras OpenFlow e os respetivos contadores, bem como os registos dos servidores, para confirmar a distribuição do tráfego.
