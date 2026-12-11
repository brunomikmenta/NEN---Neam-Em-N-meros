# NEN — NEAM em Números

Painel de indicadores do NEAM (PUC-Rio), feito com **Django + TypeScript + HTML/CSS**,
lendo o banco `neam_prod_old` (PostgreSQL).

- **Página pública** (`/`): números principais, calculados automaticamente.
- **Área da equipe** (`/equipe/`): indicadores detalhados por edição e **Gerar relatório**
  (um ano ou todos os anos), pronto para imprimir/salvar em PDF.
  O botão só aparece para administradores logados. A URL recusa quem não tem login de administrador.

## Como rodar (local)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
npm install
npm run build                      # compila frontend/src/*.ts -> painel/static/painel/js
.venv\Scripts\python manage.py migrate   # cria as tabelas do painel no esquema "nen"
.venv\Scripts\python manage.py runserver 8001
```

Abra http://127.0.0.1:8001/. Durante o desenvolvimento do front, use `npm run watch`.

### Banco de dados

- Conexão: usuário `claude_dev` em `localhost:5432/neam_prod_old` (dá para mudar com as variáveis
  `NEN_DB_NAME`, `NEN_DB_USER`, `NEN_DB_HOST` e `NEN_DB_PORT` ou com um arquivo `.env`).
- A senha **não** fica no projeto: vem do `%APPDATA%\postgresql\pgpass.conf`.
- Os dados do NEAM (esquema `public`) são **somente lidos**. As contas e sessões do painel ficam no
  esquema **`nen`**, separadas do `auth_user` do sistema de inscrições.

## Contas de administrador

Não existe cadastro pelo site: quem cuida do banco cria as contas.

```powershell
.venv\Scripts\python manage.py criar_admin maria --nome "Maria Silva" --email maria@puc-rio.br
.venv\Scripts\python manage.py criar_admin maria --desativar     # bloqueia o acesso
```

A senha é pedida no terminal e gravada com hash (PBKDF2). Por isso não é prático criar contas com
`INSERT` puro em SQL. Para listar as contas:
`select username, is_staff, is_active, last_login from nen.auth_user;`

## Organização

| Caminho | O que é |
|---|---|
| `painel/consultas.py` | Leitura do banco e cálculo de todas as estatísticas (só agregados) |
| `painel/normaliza.py` | Unificação semântica de textos livres: bairros, cursos, locais, profissões, destinos |
| `painel/acesso.py` | Regra de acesso da área da equipe (`is_staff` + conta ativa) |
| `frontend/src/graficos.ts` | Gráficos em SVG (colunas, barras, linhas, pirâmide, funil, mapa de calor, Sankey, mapa) |
| `frontend/src/painel.ts` | Montagem das seções e transições ao rolar |
| `frontend/src/relatorio.ts` | Página do relatório |

## Decisões sobre os dados

- **Mesmo jovem, vários cadastros**: o sistema cria um cadastro novo a cada edição. Inscrições são
  unificadas por documento **ou** nome + data de nascimento (4.594 inscrições → ~2.800 jovens).
- **Jornada (Sankey)**: as bases do Ciclo Básico e do NEAM geral não são ligadas. A associação é feita
  pelo mesmo critério acima. "Efetivado/contratado" é lido do texto livre de motivo/destino do desligamento.
  A tabela `trabalho` não é usada.
- **Bairros**: grafias diferentes são unificadas (`rocinha`, `Rocinha - RJ`, `Estrada da Gávea` → Rocinha).
  Na página pública, bairros com menos de 5 jovens são somados em "Outros" (`NEN_MINIMO_GRUPO`).
- **Ano da edição** = ano do rótulo (2026.1 conta em 2026, mesmo com inscrições abertas em dez/2025).
- **Certificados** = certificados gerados registrados no log (eventos 73, 88, 89 e 90), a partir de mar/2022.
- O mapa usa o centro aproximado de cada bairro (`normaliza.COORDENADAS`). O fundo são blocos do
  Esri World Street Map, baixados pelo navegador de quem abre a página. Sem internet, o fundo fica liso.
- **Cursos de Férias = Ciclo Básico**: no sistema, as edições 2021.2 a 2023.1 se chamavam "Cursos de Férias".
  A partir de 2023.2 passaram a se chamar "Ciclo Básico Iniciando Habilidades e Competências". São a mesma
  tabela de eventos e a mesma grade de cursos, com aulas nas férias escolares (janeiro e julho). Por isso o
  painel trata todas as edições como Ciclo Básico.
- As estatísticas ficam 10 min em cache na memória (`NEN_CACHE_SEGUNDOS`).

## O que cada seção mostra

Explicação de cada gráfico, de onde vem o número e o que ele **não** mostra. Os textos curtos ficam no
site; os detalhes ficam aqui.

### Página pública

- **NEAM em números**: cartões com os totais.
  - *Jovens que se inscreveram no Ciclo Básico* conta pessoas (o mesmo jovem inscrito em várias edições
    conta uma vez). O detalhe mostra o total de inscrições, que é maior.
  - *Jovens que estudaram no Ciclo Básico* são os inscritos selecionados que viraram alunos.
  - *Efetivados, contratados ou estagiários* soma os dois destinos da jornada (ver abaixo).
  - *Certificados gerados* conta quantas vezes a equipe gerou um certificado em PDF, segundas vias
    incluídas, a partir de mar/2022 (quando o registro de atividades começou).
- **Inscritos a cada edição**: inscrições enviadas em cada edição (não é o número de pessoas).
- **Candidatos por vaga**: inscritos da edição ÷ soma das vagas das turmas.
- **Cursos oferecidos**: todos os nomes de curso que já tiveram turma, em ordem alfabética. Grafias
  diferentes do mesmo curso entre edições foram unificadas.
- **Categorias de cursos mais procurados**: quantas vezes um curso de cada categoria foi marcado como
  preferência na inscrição (qualquer opção), somando as edições. Cursos parecidos de edições diferentes
  formam uma categoria (regras em `normaliza._REGRAS_CURSO`); por exemplo, *Estamparia e impressão gráfica*
  junta as oficinas de serigrafia, sublimação e impressões gráficas.
- **Funil de cada edição**: da inscrição à matrícula, por edição (ver a área da equipe).
- **Idade e sexo dos jovens inscritos** e **Diversidade no NEAM** (ver a área da equipe).
- **De onde vêm os jovens**: jovens por bairro de residência, cada um contado uma vez (no bairro da
  primeira inscrição). Na página pública só aparecem bairros com 5 ou mais jovens; os demais são somados
  em "Outros bairros". A bolha fica no centro aproximado do bairro, não no endereço. O mapa abre
  enquadrando todos os pontos; dá para aproximar com Ctrl + rolagem, duplo clique, botões ou pinça.
- **Instituições parceiras**: total de registros na tabela de instituições do sistema do NEAM.
- **Linha do tempo das edições**: abertura das inscrições, período de aulas e cursos de cada edição.
- **De aluno a Jovem Aprendiz**: alunos do NEAM (programa de formação, não o Ciclo Básico) agrupados pelo
  ano de ingresso.
  - *Tornaram-se aprendizes*: o motivo de desligamento diz "virou aprendiz", ou a mesma pessoa
    (documento ou nome + nascimento) aparece cadastrada como aprendiz.
  - *Ainda são alunos*: sem data nem motivo de desligamento no cadastro. Por isso os anos recentes
    quase não têm aprendizes: a maioria ainda está no programa.
  - O resto da barra fica em cinza, sem legenda nem dica: são os alunos desligados por outro motivo
    (desistência, falta de presença ou desempenho, expulsão, fim do prazo ou motivo não informado).
- **A jornada dos jovens** (Sankey): o caminho das pessoas entre as duas bases do sistema.
  - As bases do Ciclo Básico e do NEAM geral não são ligadas. A mesma pessoa é reconhecida pelo
    documento ou por nome + data de nascimento.
  - *Alunos do Ciclo Básico*: foram selecionados e estudaram no Ciclo Básico.
  - *Entraram direto no NEAM*: alunos ou aprendizes do NEAM que não estudaram no Ciclo Básico. Inclui quem
    nunca se inscreveu (indicação, seleção própria do NEAM, ou antes de o Ciclo Básico existir no sistema,
    em 2021) e quem se inscreveu mas não chegou a estudar.
  - *Somente o Ciclo Básico*: estudaram no Ciclo Básico e não aparecem no cadastro do NEAM.
  - *Alunos do NEAM* → *Jovens Aprendizes*, *Ainda são alunos* ou *Não concluíram/Motivo não informado*
    (mesmos critérios da seção anterior). *Não concluíram/Motivo não informado* inclui quem não terminou o curso
    do NEAM: desistentes, desligados por falta de presença ou desempenho, expulsos, quem chegou ao fim do
    prazo e quem saiu sem motivo informado.
  - Destinos dos aprendizes, lidos do texto livre do desligamento (motivo + destino):
    *Efetivados / contratados* (texto com "efetivado" ou "contratado"), *Estágio* (texto com
    "estágio"; "efetivado como estagiário" conta aqui). Quem não informou o destino aparece como
    *Concluíram o contrato* (texto fala em término/prazo/conclusão), *Não concluíram* (tem
    desligamento sem esses termos) ou *Em andamento* (sem desligamento).

### Área da equipe (além das seções acima)

- **Funil de cada edição**: da inscrição à matrícula; cancelamentos saem na etapa em que aconteceram.
  *Sorteadas* = receberam posição no sorteio (status 2, 3 ou 4); *Liberadas* = chamadas para a vaga (status 3 ou 4).
- **Idade e sexo dos jovens inscritos**: idade na data da inscrição; cada jovem conta uma vez.
- **Diversidade no NEAM**: % de jovens por cor/raça/etnia (`cor_raca_etnia` do cadastro, categorias do IBGE,
  `normaliza.etnia`). Cada jovem conta uma vez; vale a declaração se houver uma em qualquer inscrição do recorte.
  "Não declarada" fica por último. Grupos com menos de `NEN_MINIMO_GRUPO` jovens vão para "Outras"; se "Outras"
  ainda ficar pequeno, o menor grupo visível entra nele também, para não dar para deduzir qual é.
- **Procura × vagas × matrículas por curso** e **Candidatos por vaga, por curso**: por turma, na edição
  escolhida.
- **Taxa de ocupação das turmas**: matrículas ÷ vagas. Acima de 100% = mais alunos que vagas previstas.
- **Quem escolhe um curso também escolhe…**: jovens que marcaram os dois cursos entre as preferências.
- **Os alunos estudaram o curso que queriam?**: matrículas segundo a opção (1ª, 2ª…) marcada na inscrição.
- **Quando as famílias fazem a inscrição**: a partir do registro de atividades (desde mar/2022).
- **Vagas reservadas × vagas abertas**: soma das vagas das turmas de cada edição.
- **Ocupação declarada**: profissão informada pelo responsável dono da conta (cada responsável conta uma
  vez), em texto livre agrupado por semelhança. Textos que nenhuma regra reconhece vão para "Outras".
- **Onde as aulas acontecem**: número de turmas por local.
- **Alunos, aprendizes e voluntários ao longo do tempo**: pessoas ativas em algum momento do ano (entre
  ingresso e desligamento). Registros sem data de ingresso válida ficam de fora.
- **Atividades mais frequentadas** e **Participação em eventos e passeios**: inscrições de alunos e
  aprendizes registradas no sistema do NEAM.
- **Usuários ativos no sistema**: logins por semana.

