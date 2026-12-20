<img src="../app/frontend/public/PISTAS_logo.png" alt="Logótipo da PISTAS" width="90">

# Memória Descritiva

## A PISTAS: Plataforma Inteligente de Stands Tolerante a Avarias do Sudeis

- **Nome completo do Aluno:** Muhammad Sudeis Abdul Latif Sacoor
- **Número de estudante:** 20241707
- **Curso/ Unidade curricular:** Licenciatura em Engenharia Informática (L-EI) / Projeto de Desenvolvimento de Software
- **Ano curricular/ Semestre:** 3.º ano / 5.º semestre (2026/2027)
- **Docentes Projeto Multidisciplinar:** Rui Pascoal e Miguel Boavida (Projeto de Desenvolvimento de Software); Rui Ramos (Engenharia de Software); Sérgio Nunes e Pedro Brandão (Segurança Informática); Pedro Rosa (Sistemas Distribuídos); Samuel Gomes (Inteligência Artificial)

*Relatório final, versão definitiva (3.ª entrega), 20 de dezembro de 2026.*

## Resumo

Num aeroporto, cada avião estacionado ocupa um stand, o lugar marcado onde embarca e desembarca passageiros. Dois aviões não podem ocupar o mesmo stand ao mesmo tempo, mas a coordenação entre as empresas envolvidas depende de comunicação entre elas, e um erro gera atrasos. A PISTAS é uma aplicação web para reservar e gerir os stands do Aeroporto de Lisboa (LPPT). O utilizador principal é o despachante, a pessoa de uma companhia aérea que planeia os voos e pede o stand de cada avião. Se o stand estiver livre e a aeronave couber, o pedido é aprovado na hora. Se for recusado, o módulo de inteligência artificial explica que regras falharam e propõe até cinco stands alternativos. A ANA, que gere os aeroportos portugueses, revê o plano, remove alocações e decide os reportes dos controladores, e a companhia é avisada. O despachante pode pedir assistência em terra a uma das sete empresas licenciadas pela ANAC, que só vê os pedidos dirigidos a ela.

O desafio técnico está na parte "tolerante a avarias". A regra que nunca pode falhar é que um stand não tenha duas reservas sobrepostas, nem quando vários despachantes pedem ao mesmo tempo, nem quando parte do sistema falha. Por isso a regra é imposta pela própria base de dados, e um pedido repetido por engano não cria uma reserva duplicada.

Na versão final, o utilizador abre um só endereço HTTPS (a entrada), que passa cada pedido a um de dois frontends; dois balanceadores nginx, ambos ativos, repartem a API por três backends FastAPI sem estado, e estes escrevem num cluster MariaDB Galera de três nós com replicação síncrona e quórum. A inteligência artificial é um solver de satisfação de restrições (CSP) escrito de raiz, com procura com retrocesso, forward checking e a heurística MRV, integrado no fluxo principal: cada pedido de stand passa por ele. A segurança inclui HTTPS, cifra dos dados em repouso nos três nós, palavras-passe com Argon2id, permissões por papel verificadas no backend, limite de tentativas de início de sessão e um registo de auditoria replicado. Os testes de faltas T1 a T10 matam contentores, nós da base de dados, os balanceadores e um frontend durante o uso, e isolam um nó da rede: em nenhum cenário houve reservas duplicadas. Quando o cluster perde a maioria, o sistema fica só de consulta: o plano continua visível, mas nada é gravado. Faço o projeto sozinho, com dados reais dos stands do LPPT e voos e contas simulados.

## 1. Contexto/ Introdução

### 1.1. Problema abordado

Um stand é o lugar do aeroporto onde um avião fica parado. Só pode haver um avião de cada vez em cada stand, e várias entidades (companhias, a ANA, empresas de assistência em terra, controladores) precisam de saber o que está ocupado e quando. Se duas reservas se sobrepõem, o resultado são atrasos e trabalho de correção à última hora.

O problema técnico é garantir no máximo uma reserva por stand em cada intervalo de tempo, mesmo com vários utilizadores a pedir ao mesmo tempo e com partes do sistema a falhar.

### 1.2. Motivação

Escolhi um tema de aviação porque é a área da minha vida. Futuramente, pretendo ser piloto comercial, e obtive várias informações através de pilotos da TAP, Air Mozambique e um piloto da Etihad. O problema das reservas é também um bom exemplo real de sistemas distribuídos: tem concorrência, tem consistência de dados e tem consequências claras quando falha.

A minha ideia inicial era uma aplicação virada para pilotos. Percebi que o âmbito era demasiado complexo para um trabalho individual e que, na prática, os dados passam de empresa para empresa através dos despachantes. Por isso redesenhei a PISTAS para o despachante.

### 1.3. Objetivos

O objetivo geral é permitir reservar stands no LPPT sem conflitos e com tolerância a avarias. Os objetivos específicos, e o estado final de cada um:

| Objetivo | Estado final |
|---|---|
| Permitir ao despachante pedir um stand para um avião (matrícula, voo, origem, tipo ICAO) | Cumprido |
| Detetar conflitos e impedir reservas sobrepostas | Cumprido (regra na base de dados, testada em T1 a T10) |
| Aprovar automaticamente os pedidos sem conflito | Cumprido |
| Explicar a recusa e propor stands com um solver CSP | Cumprido (módulo integrado em cada pedido) |
| A ANA revê o plano, remove alocações e decide os reportes, com aviso à companhia | Cumprido |
| Pedido de assistência em terra visível só para a empresa escolhida, respeitando a licença ANAC | Cumprido |
| Controladores consultam o plano, reportam erros e veem a decisão | Cumprido |
| Autenticação, hash de palavras-passe, permissões por papel, auditoria | Cumprido |
| Cifra dos dados em trânsito (HTTPS) e em repouso | Cumprido |
| Sem ponto único de falha nas camadas de frontend, balanceador, backend e base de dados | Cumprido e testado (T1 a T10). A entrada é um só contentor num PC (secção 4.2) |

## 2. Processo

### 2.1. Metodologia utilizada

Desenvolvimento ágil e incremental, em iterações curtas, cada uma terminada com uma versão a funcionar e registada em commits no GitHub. Na 1.ª fase construí o sistema completo num só nó, com a regra de não sobreposição validada antes de escrever o backend (um spike em InnoDB e em Galera). Na 2.ª fase distribuí o sistema por três backends e três nós de base de dados e testei falhas (T1 a T8). Na 3.ª fase integrei o módulo de IA do Milestone 2, retirei o que não acrescentava valor (os alertas por e-mail), acrescentei o segundo frontend, a entrada única à frente deles e o segundo balanceador, o modo só de consulta quando o cluster perde a maioria, a vista do sistema para o supervisor e a remoção de companhias, ativei a cifra em repouso e repeti todos os testes (T1 a T10) com o código final. As decisões ficam registadas por escrito em `04_Documentacao_Tecnica/` e as medições em `06_Dados_Investigacao/`.

### 2.2. Ferramentas utilizadas

Git e GitHub para o código e para o arquivo documental (https://github.com/oastghost/PISTAS), Markdown para a documentação, aplicações da JetBrains para escrever o código, Docker e Docker Compose para correr os componentes, Mermaid para os diagramas, pytest e ruff para testes e qualidade do código, e o Microsoft Edge em modo headless para as capturas de ecrã e os PDF.

### 2.3. Tecnologias utilizadas

| Camada | Tecnologia | Razão |
|---|---|---|
| Entrada | nginx 1.27 com TLS, `https://localhost:8443` | Um só endereço; passa cada pedido a um frontend que responda |
| Frontend (x2) | React, Vite, TypeScript, servido por nginx | Um ecrã por perfil; os dois são iguais e qualquer um pode cair |
| Balanceadores (x2) | nginx 1.27, ambos ativos | Repartem a API pelos backends, reenviam pedidos falhados, limite de logins; cada sessão fica num caminho (hash do token) |
| Backend (x3) | Python 3.12, FastAPI, em 3 contentores Docker | Sem estado, qualquer instância serve qualquer pedido |
| Base de dados | MariaDB 11.4 em cluster Galera de 3 nós | Replicação síncrona e maioria (quórum) para decidir em caso de falha |
| IA | Solver CSP próprio em Python (`stand_request.py`) | Escrito de raiz, só com a biblioteca standard |
| Segurança | TLS 1.2/1.3, HSTS, Argon2id, JWT, cifra AES em repouso (`file_key_management`) | Ver secção 3.1 |
| Contentores | Docker e Docker Compose, 3 redes (`web`, `app`, `db`) | Cada camada só vê a seguinte |

Escolhi a MariaDB porque já trabalhei com ela e com o MySQL, e porque suporta `WITHOUT OVERLAPS`, que põe a regra principal na própria base de dados. O Galera replica os dados entre nós, e três nós dão maioria para decidir em caso de falha. Na 1.ª entrega admiti usar o OR-Tools para o solver; acabei por escrever o solver de raiz para controlar e explicar cada técnica usada.

### 2.4. Estrutura da equipa

O trabalho é individual e foi aprovado pelos docentes. Sou o responsável por toda a conceção, desenvolvimento, testes e documentação. O histórico de commits no GitHub é o registo do meu contributo.

## 3. Resultados

### 3.1. Descrição da solução desenvolvida

**Arquitetura.** O browser abre um só endereço, `https://localhost:8443` (Figura 9). A entrada termina o HTTPS e passa cada pedido a um dos dois frontends; se um não responder, passa ao outro e o utilizador não nota. O frontend serve a aplicação React e passa os pedidos `/api` aos dois balanceadores, ambos ativos, e salta o que não responder. Cada balanceador reparte os pedidos pelos três backends, idênticos e sem estado. A escolha do frontend, do balanceador e do backend é feita pelo token da sessão (hash consistente), por isso cada sessão segue um só caminho, e muda de caminho só quando um componente falha. Cada backend prefere um nó Galera diferente e passa para outro se este falhar. Os nós replicam de forma síncrona e só aceitam escritas enquanto tiverem a maioria (2 de 3). Há três redes Docker: `web` (entrada, frontends e balanceadores), `app` (balanceadores e backends) e `db` (backends e base de dados). Só a entrada tem porta publicada. Os componentes estão na Figura 10 e o modelo de dados na Figura 13.

**A regra principal.** A tabela `stand_block` tem uma linha por reserva ativa e a restrição `UNIQUE (stand_id, occupied WITHOUT OVERLAPS)`. O período ocupado inclui 30 minutos de espera entre voos. A base de dados recusa qualquer reserva que se sobreponha, seja qual for o backend que a enviou. Cada pedido traz um identificador gerado pelo cliente, por isso repetir um pedido devolve a mesma reserva e nunca cria outra. É isto que torna seguro reenviar um POST falhado para outro balanceador ou outro backend (Figuras 11 e 12). Quando dois nós aceitam pedidos sobrepostos ao mesmo tempo, o perdedor recebe o erro 1213 e o backend repete o pedido, por isso o despachante só vê uma recusa verdadeira.

**Tolerância a faltas.** Dois frontends, dois balanceadores, três backends e três nós: qualquer um deles pode cair sem parar o serviço. A falha é detetada em cada camada: a entrada, o frontend e o balanceador detetam a ligação recusada ou o tempo esgotado (2 s) e passam ao seguinte, deixando o que falhou de fora durante 5 s; o backend verifica `wsrep_ready` em cada ligação e passa ao nó seguinte se falhar (um nó sem maioria ainda responde a `SELECT 1`); o Galera deteta o nó que deixou de responder e recalcula a maioria; e o Docker reinicia os contentores que caem.

**Modo só de consulta.** Se nenhum nó tiver maioria (dois de três em queda), o backend usa o nó que ainda responde só para leituras (`wsrep_dirty_reads`). O plano continua visível e o início de sessão funciona; qualquer gravação é recusada com 409 `READ_ONLY` e nada é escrito, por isso o nó sozinho nunca se afasta dos outros. As respostas levam o cabeçalho `X-Read-Only: 1` e o browser mostra o aviso "Modo só de consulta" (Figura 17). Quando os nós voltam, sincronizam sozinhos e o sistema volta a gravar. Na aviação, perder a escrita durante uns minutos é preferível a gravar reservas que os outros nós não veem.

**Vista do sistema.** O supervisor tem uma página que mostra o estado de cada componente (entrada, frontends, balanceadores, backends e nós da base de dados) e o caminho seguido pelo seu próprio pedido (Figura 18). O modelo de faltas está no Anexo B e os resultados dos testes na secção 3.4.

**Inteligência artificial: solver CSP.** O módulo `stand_request.py` (o protótipo do Milestone 2 de IA, ligado à aplicação) trata cada pedido como um problema de satisfação de restrições. A variável é o stand do avião; o domínio são os 84 stands reais do LPPT; as restrições são que a aeronave caiba (envergadura), que o stand esteja livre nesse período mais 30 minutos, e que a ANA não tenha retirado esse stand a essa matrícula. O motor é genérico (`Constraint`, `CSP`) e usa procura em profundidade com retrocesso, forward checking e a heurística MRV, com os valores preferidos tentados primeiro: o mesmo apron, depois a menor envergadura por usar. Em cada `POST /api/reservations`, `verify` diz se o pedido cumpre todas as regras e quais falham (`TOO_SMALL`, `OCCUPIED`, `REMOVED_BY_ANA`); se falhar, `alternatives` devolve até cinco stands válidos, ordenados, e o despachante aceita um com um clique (Figura 4). O módulo só lê: quem decide em definitivo é a base de dados, por isso um erro do solver nunca cria uma reserva duplicada. Foi validado contra um oráculo independente em 2000 cenários aleatórios (as 9602 propostas foram todas válidas e iguais às do oráculo), e responde em menos de 0,3 ms com o aeroporto cheio.

**Segurança.**
- Dados em trânsito: HTTPS com TLS 1.2 e 1.3 na entrada e nos frontends, HSTS e cabeçalhos `X-Content-Type-Options` e `X-Frame-Options`. O certificado é autoassinado (ambiente de desenvolvimento).
- Dados em repouso (opcional, ativa nesta instalação quando `DB_ENCRYPTION_KEY` está definida): os três nós cifram as tabelas, o redo log, o binlog e os ficheiros temporários com AES (`file_key_management`, `innodb_encrypt_tables = FORCE`). A chave vem de `DB_ENCRYPTION_KEY`, fora do repositório, e é escrita no arranque só dentro do contentor. Verificado: as 14 tabelas da PISTAS estão cifradas nos 3 nós e os ficheiros `.ibd` já não contêm texto legível (Figura 15).
- Palavras-passe guardadas só com Argon2id e sal aleatório, mínimo de 12 caracteres, mudança obrigatória no primeiro acesso. O início de sessão faz o mesmo trabalho quando o utilizador não existe, para não revelar quais as contas que existem.
- Sessões com token JWT. O estado da conta é lido da base de dados em cada pedido, por isso uma conta desativada perde o acesso de imediato.
- Permissões por papel verificadas no backend. Cada despachante só pede voos com os prefixos da sua companhia e só vê os avisos da sua companhia; cada empresa de assistência só vê os pedidos dirigidos a ela.
- Os balanceadores limitam o início de sessão e a mudança de palavra-passe por endereço (5 por minuto em cada um, resposta 429). Os pedidos de início de sessão, ainda sem token, vão todos ao mesmo balanceador, por isso o limite efetivo é de 5 por minuto.
- Registo de auditoria (`audit_log`) de inícios de sessão, falhas de início de sessão, remoções e decisões da ANA, criação e desativação de contas, criação e remoção de companhias, prefixos e redefinições de palavra-passe, sem guardar palavras-passe. Fica no cluster, por isso está replicado nos três nós e sobrevive à falha de qualquer componente; a ação e o seu registo são gravados na mesma transação.
- Segredos em variáveis de ambiente, fora do repositório (só existe `.env.example`); a base de dados não tem porta publicada.

### 3.2. Funcionalidades principais

- Pedido de stand por matrícula, voo de chegada, origem (ICAO), tipo de aeronave (pesquisa por código ICAO) e período, com aprovação automática (Figura 4).
- Verificação de conflitos garantida pela base de dados.
- Quando o pedido é recusado: as regras violadas e até cinco stands alternativos propostos pelo solver CSP, aceites com um clique.
- Revisão do plano pela ANA, que remove alocações e decide os reportes dos controladores (remover ou manter), com aviso à companhia (Figura 5).
- Aviso à companhia quando uma alocação é removida, com o contacto da ANA; cada despachante marca os avisos como lidos.
- Gestão de companhias, prefixos de voo, empresas de assistência e contas de todos os perfis pelo supervisor da ANA, com registo de alterações (Figura 6). Uma companhia ou empresa só pode ser removida quando não tem alocações por concluir; as suas contas são desativadas e as alocações passadas mantêm o nome.
- Vista do sistema para o supervisor, com o estado de cada componente (Figura 18).
- Primeiro início de sessão com mudança obrigatória de palavra-passe.
- Pedido de assistência em terra a uma das sete empresas licenciadas pela ANAC no LPPT; as cinco que só podem assistir aeronaves até 10 t ou 20 lugares são recusadas para aviões maiores (Figura 8).
- Vista do controlador com o plano completo, botão de reporte e a decisão da ANA sobre cada reporte (Figura 7).
- Início de sessão com permissões por papel (Figura 3).
- Funcionamento mantido quando um frontend, um balanceador, um backend ou um nó da base de dados falha, sempre no mesmo endereço; só de consulta quando o cluster perde a maioria.

### 3.3. Contributos relevantes

- Redefini o âmbito: de uma aplicação para pilotos para uma ferramenta de despachantes, viável para um trabalho individual.
- A regra de não sobreposição é garantida na base de dados, e não só no código, e foi verificada num cluster Galera de três nós antes de escrever o backend.
- Escrevi um solver CSP de raiz e validei-o contra um oráculo em 2000 cenários, com medições de tempo e de qualidade das propostas.
- Os pedidos são idempotentes, o que torna seguro o reenvio automático entre balanceadores e entre backends.
- Dupliquei todas as camadas por trás da entrada e demonstrei-o com os testes T1 a T10 contra a pilha completa, incluindo o modo só de consulta sem maioria e o procedimento de recuperação total.
- Escrevi a documentação a pensar em quem não conhece aviação, com glossário (Anexo A).

### 3.4. Testes e resultados

**Testes automáticos.** 73 testes unitários e de integração passam (`06_Dados_Investigacao/medicoes/testes.txt`): regras de reserva, concorrência (20 pedidos simultâneos, 1 aprovado), idempotência, contas e permissões, remoção de companhias, prefixos, primeiro acesso, a vista do sistema e o módulo de IA.

**Testes de faltas.** Executados com `docker kill` (queda abrupta, sem aviso ao cluster) contra o sistema completo, com o reinício automático do Docker desligado durante o teste para a avaria não ser escondida. Resultados em `06_Dados_Investigacao/medicoes/testes_cluster.txt` e na Figura 14.

{{TABELA_FALTAS}}

**Desempenho e IA.** Um pedido aprovado demora 31 ms de mediana pela pilha completa (HTTPS, balanceador, backend, cluster). O módulo de IA verifica um pedido em 0,008 ms e propõe alternativas em menos de 0,3 ms mesmo com o aeroporto cheio. Detalhes em `06_Dados_Investigacao/medicoes/`.

**Testes com utilizadores.** Três pessoas fizeram as tarefas do guião (`06_Dados_Investigacao/testes_utilizadores/`), duas delas da área (uma técnica de assistência em escala na Portway e um despachante). Acharam a aplicação fácil e rápida. O único problema foi o campo de origem, que pede o código ICAO do aeroporto sem ajudar a descobri-lo.

## 4. Reflexão/ Conclusões

### 4.1. Lições aprendidas

Pôr a garantia na base de dados tornou o resto simples de raciocinar: os backends não precisam de coordenação entre si, e por isso foi fácil acrescentar redundância nas camadas de cima. Testar avarias a sério mostrou comportamentos que a teoria não prevê, como o erro 1213 numa corrida entre nós, ou o facto de uma queda abrupta custar a maioria enquanto uma paragem limpa não custa. Rever a arquitetura com os olhos de "o que acontece se isto cair?" levou-me a encontrar os últimos pontos únicos de falha (o único balanceador e os dois endereços dos frontends) e a resolvê-los, e a trocar a recusa total sem maioria por um modo só de consulta. Retirar uma funcionalidade (os alertas por e-mail) que não acrescentava ao problema central também foi uma decisão importante. E reduzir o âmbito cedo, ainda na 1.ª entrega, foi o que tornou possível chegar a um sistema distribuído testado sozinho.

### 4.2. Limitações

- Assume-se que no máximo 1 dos 3 nós da base de dados falha ao mesmo tempo. Com dois nós em queda abrupta o sistema fica só de consulta, por escolha.
- Todos os contentores correm na mesma máquina: não foram testadas latência nem perda de pacotes entre máquinas, e a queda da própria máquina para tudo.
- A entrada é o único contentor sem réplica: num PC só um pode ter a porta 8443. Em produção seria um par com o mesmo endereço IP (keepalived).
- Quando um balanceador cai, o primeiro pedido que lhe calha pode receber 504; o browser repete-o uma vez com o mesmo identificador.
- A verificação de saúde do nginx é passiva e o certificado TLS é autoassinado.
- A replicação entre nós Galera e o tráfego interno entre camadas não são cifrados (correm em redes Docker internas); a cache de replicação do Galera (`gcache`) não é cifrada. A chave de cifra em repouso está no `.env`, sem um gestor de chaves.
- O módulo de IA verifica um pedido de cada vez; não otimiza o plano do dia inteiro, e "mesmo apron primeiro" pode propor um stand grande a um avião pequeno.
- Os voos, as contas e as equipas de handling são simulados; não há ligação a sistemas reais da ANA ou dos handlers.
- Não há recuperação de palavra-passe esquecida (só a supervisão a redefine).
- Sem interface para pilotos, sem mapa em tempo real, sem aplicação móvel e sem IoT.

### 4.3. Trabalho futuro

Correr os nós em máquinas diferentes e medir latência e perdas de pacotes; cifrar a replicação Galera e o tráfego interno com TLS; guardar a chave de cifra num gestor de chaves; duas entradas com o mesmo IP (keepalived) e verificação de saúde ativa; um certificado TLS válido; recuperação de palavra-passe; pesquisa do aeroporto de origem pelo nome; e usar o solver para reorganizar o plano de um dia inteiro. Fora do âmbito atual, mas possíveis: mapa em tempo real, aplicação móvel e interface para pilotos.

## 5. Imagens

Todas as imagens têm pelo menos 3000 px no maior lado, sem marcas de água e sem compressão excessiva. Estão em `02_Imagens/` (capturas, resultados e cópias dos diagramas principais) e `04_Documentacao_Tecnica/diagramas/` (todos os diagramas, em PNG e SVG, com o código-fonte Mermaid).

### a) Processo de trabalho

O histórico de commits no repositório GitHub documenta o processo, por fases (secção 2.1).

### b) Conceitos

![](../02_Imagens/11_casos_de_uso.png)
*Figura 1. Diagrama de casos de uso: atores e funcionalidades da PISTAS*

![](../04_Documentacao_Tecnica/diagramas/06-estados-cluster.png)
*Figura 2. Estados do cluster de base de dados e o que provoca cada transição*

### c) Protótipos e e) Mockups

A interface foi desenvolvida diretamente em código, primeiro contra uma API simulada (`VITE_USE_MOCK=true`) e depois contra o backend real. O protótipo do módulo de IA (Milestone 2) foi integrado sem alterações no motor.

### d) Interfaces

![](../02_Imagens/01_login.png)
*Figura 3. Início de sessão*

![](../02_Imagens/03_despachante_alternativas.png)
*Figura 4. Pedido recusado pelo módulo de IA, com a regra violada e os stands alternativos propostos (despachante)*

![](../02_Imagens/04_ana_plano_reportes.png)
*Figura 5. Revisão do plano pela ANA, com os reportes dos controladores por decidir*

![](../02_Imagens/05_supervisor_contas.png)
*Figura 6. Gestão de companhias, prefixos, empresas de assistência e contas (supervisor da ANA)*

![](../02_Imagens/06_controlador.png)
*Figura 7. Vista do controlador, com o plano e o resultado dos reportes enviados*

![](../02_Imagens/07_handler.png)
*Figura 8. Vista da empresa de assistência em terra, com os pedidos dirigidos a ela*

### f) Artefactos produzidos

![](../02_Imagens/10_arquitetura.png)
*Figura 9. Diagrama de implantação: entrada, 2 frontends, 2 balanceadores, 3 backends, cluster Galera de 3 nós*

![](../04_Documentacao_Tecnica/diagramas/02-componentes.png)
*Figura 10. Diagrama de componentes: frontend, backend (rotas, segurança, reservas, módulo de IA) e base de dados*

![](../04_Documentacao_Tecnica/diagramas/03-sequencia-reserva.png)
*Figura 11. Sequência de um pedido de stand: aprovação, recusa com alternativas e corrida entre nós*

![](../04_Documentacao_Tecnica/diagramas/04-sequencia-falha.png)
*Figura 12. Sequência com falha de um balanceador, de um backend e de um nó da base de dados durante um pedido*

![](../02_Imagens/12_modelo_dados.png)
*Figura 13. Modelo de dados*

### g) Testes

![](../02_Imagens/09_testes_faltas.png)
*Figura 14. Resultados dos testes de faltas T1 a T10 com o código final*

![](../02_Imagens/13_cifra_em_repouso.png)
*Figura 15. Verificação da cifra em repouso nos três nós da base de dados*

### h) Produto final

![](../02_Imagens/02_despachante_pedido.png)
*Figura 16. Página do despachante: pedido de stand, avisos da ANA, plano por hora e lista de pedidos*

![](../02_Imagens/14_modo_so_consulta.png)
*Figura 17. Modo só de consulta: dois nós da base de dados em baixo, o plano continua visível e as gravações são recusadas*

![](../02_Imagens/15_supervisor_sistema.png)
*Figura 18. Vista do sistema (supervisor): estado de cada componente e caminho do pedido*

As Figuras 3 a 8 e 16 a 18 mostram o produto final em funcionamento.

## Ficheiros técnicos

- **Arquitetura do sistema:** Figuras 9 e 10.
- **Diagramas UML:** casos de uso (Figura 1), componentes (Figura 10), sequência (Figuras 11 e 12), implantação (Figura 9) e estados (Figura 2).
- **Estrutura da base de dados:** Figura 13 e as migrações em `app/db/migrations/` (001 a 011).
- **Capturas da aplicação:** Figuras 3 a 8 e 16 a 18.
- **Documentação técnica:** `04_Documentacao_Tecnica/` (módulo de IA, spike de não sobreposição, testes de faltas, contas e companhias, segurança).
- **Repositório GitHub:** https://github.com/oastghost/PISTAS

## Anexos

### Anexo A. Glossário

- **Stand:** lugar marcado no aeroporto onde um avião fica parado para embarque, desembarque e preparação.
- **Despachante (dispatcher):** pessoa de uma companhia aérea que planeia os voos e trata dos pedidos operacionais, incluindo o stand.
- **ANA:** empresa que gere os aeroportos portugueses e decide o que pode ficar em cada stand.
- **Ground handler:** empresa que presta serviços ao avião em terra, como bagagem, passageiros e reboque (por exemplo, Menzies e Portway).
- **Controlador (ATC):** pessoa que dirige o tráfego aéreo. Na PISTAS consulta o plano e reporta erros.
- **CSP (problema de satisfação de restrições):** forma de resolver um problema dando as regras que a solução tem de cumprir e deixando um programa (o solver) encontrar uma solução. Na PISTAS, verifica o stand pedido e propõe alternativas.
- **Docker (contentor):** forma de empacotar um programa com tudo o que precisa para correr, para o poder lançar em várias cópias.
- **Balanceador de carga:** componente que reparte os pedidos por várias cópias de um serviço e evita as que falham.
- **Galera / quórum:** cluster de base de dados que replica os dados entre nós. Só aceita escritas enquanto a maioria dos nós se vê entre si.
- **Idempotente:** repetir o mesmo pedido tem o mesmo efeito que o fazer uma só vez.
- **Conflito:** duas reservas para o mesmo stand em horas que se sobrepõem.

### Anexo B. Modelo de faltas

**Propriedade a proteger:** um stand nunca tem duas reservas sobrepostas, nem durante uma avaria. Entre "estar sempre disponível" e "nunca duplicar", a PISTAS escolhe não duplicar.

**Faltas consideradas:** paragem (crash) e omissão de contentores e nós, e partição de rede de um nó. Não se consideram falhas bizantinas (componentes que mentem) nem a queda da máquina que aloja tudo.

**Falhas simultâneas suportadas sem perda de serviço:** um frontend, um balanceador, até dois backends e um nó da base de dados, ao mesmo tempo. Com dois nós da base de dados em queda, o serviço continua só de consulta.

| Componente | Deteção | Mecanismo que mantém o serviço | Impacto no utilizador | Perda de dados | Recuperação | Teste |
|---|---|---|---|---|---|---|
| Frontend | Ligação recusada / 2 s na entrada | A entrada passa o pedido ao outro frontend | Nenhum visível, mesmo endereço | Nenhuma | Docker reinicia o contentor | T9 |
| Balanceador | Ligação recusada / 2 s no frontend | O frontend passa ao outro balanceador | No máximo um pedido repetido pelo browser | Nenhuma | Docker reinicia; o frontend volta a usá-lo | T10 |
| Backend | Erro / 2 s no nginx (2 falhas → fora 5 s) | O nginx reenvia o pedido a outro backend; pedido idempotente | Nenhum visível | Nenhuma | Docker reinicia; o nginx volta a usá-lo | T2 |
| Nó da base de dados | Ligação recusada no backend; Galera recalcula a vista | O backend passa ao nó seguinte; maioria 2 de 3 mantida | Nenhum visível | Nenhuma (replicação síncrona) | O nó volta e sincroniza por IST/SST | T1, T7, T8 |
| Rede de um nó | Galera perde o contacto | O nó isolado fica sem maioria e recusa escritas; os outros continuam | Nenhum visível | Nenhuma | O nó volta a ligar-se e sincroniza | T5 |
| Dois nós em queda | O nó restante fica `non-Primary` (`wsrep_ready` OFF) | Só de consulta: lê do nó restante, recusa gravações (409 `READ_ONLY`) | Vê o plano, não grava; aviso no ecrã | Nenhuma | O cluster refaz-se quando os nós voltam | T6 |
| Pedidos simultâneos | Certificação Galera / `UNIQUE` | A base de dados aceita um e recusa os outros | Recusa com alternativas | Nenhuma | Não se aplica | T3, T4 |
| Entrada | Ligação recusada no browser | Nenhum (único contentor num PC) | Sistema inacessível | Nenhuma | Docker reinicia o contentor | Manual |
| Três nós em queda | Nenhum nó arranca sozinho (`safe_to_bootstrap`) | Indisponível | Sistema parado | Nenhuma confirmada | `recover.ps1` arranca o nó mais avançado | Manual |

**Consistência entre réplicas:** a replicação Galera é síncrona e certificada: uma transação só é confirmada depois de todos os nós da maioria a aceitarem, e a regra `WITHOUT OVERLAPS` é verificada em cada nó. Os backends leem com `wsrep_sync_wait = 1`, por isso uma leitura vê sempre as escritas já confirmadas. Detalhes em `04_Documentacao_Tecnica/testes-de-faltas.md`.

### Anexo C. Ficheiros de identidade

`PISTAS_logo.png` e `favicon.svg`, em `app/frontend/public/`.

<img src="../app/frontend/public/PISTAS_logo.png" alt="PISTAS_logo.png" width="120"> <img src="../app/frontend/public/favicon.svg" alt="favicon.svg" width="48">
