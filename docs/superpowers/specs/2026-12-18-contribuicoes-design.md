# Contribuições de visitantes com aprovação por Pull Request

## Intenção

Visitantes do site público podem sugerir material que ajude no estudo: um arquivo (PDF, TXT ou Markdown) ou uma
anotação escrita na hora. Nada entra na base do LLM sem a aprovação do dono do projeto. O dono não quer construir
nem manter uma área de administrador: a revisão acontece no GitHub, onde ele já tem login, histórico e notificações.

## Objetivos

- Qualquer visitante envia um arquivo ou uma anotação pelo site, sem login.
- Cada envio vira um Pull Request num repositório **privado** de contribuições. Merge = aprovado; Close = recusado.
- Depois do merge, o material entra na base automaticamente: a imagem é reconstruída e o Space atualiza.
- No chat, trechos de contribuições aparecem com citação própria (título, autor/fonte, página).

## Não objetivos

- Área de administrador, login ou painel de moderação no próprio site.
- Edição ou exclusão de um envio pelo visitante depois de enviado.
- Questões de simulado vindas de contribuições (só entram como texto de consulta).
- Aprovar ou recusar sem passar pelo GitHub.

## Anti-objetivos (seria um fracasso mesmo funcionando)

- Algum conteúdo entrar na busca do LLM sem merge do dono.
- Envios pendentes ficarem visíveis ao público (por isso o repositório de contribuições é privado).
- O token do GitHub chegar ao navegador, a um log ou a uma mensagem de erro.
- Envios se perderem porque o disco do Space foi apagado (por isso nada fica guardado no servidor).
- Dados pessoais do visitante (IP, identificador anônimo) irem para o PR.

## Restrições

- Hospedagem: Hugging Face Spaces gratuito; disco temporário, sem terminal. O servidor não guarda envios.
- O índice é montado no build da imagem (`rag ingest` no Dockerfile); a imagem pública contém o texto do material
  aprovado. A decisão sobre direitos autorais é do dono no momento do merge.
- A ingestão atual remove do índice todo `doc_id` que não encontra na passagem: as contribuições precisam ser lidas
  na mesma passagem que os DOCs.
- O parser atual exige o formato dos DOCs (`DOC NN. Tema`, prioridade, 7 seções); contribuições usam um leitor
  genérico.
- Uso local continua igual quando nada de contribuições está configurado.

## Abordagens consideradas

1. **Pull Request num repositório privado** — escolhida pelo dono. A revisão usa o GitHub (login, visualização de
   PDF, notificações, histórico); merge já dispara a reconstrução; nada fica no disco temporário do Space. Custo: um
   token do GitHub no Space e um repositório privado a mais.
2. **E-mail com anexo** — simples de construir, mas aprovar é manual (baixar, copiar, ingerir, push) e não há
   registro de pendentes, aprovados e recusados.
3. **Revisão pelo terminal** (`rag pendentes`, `rag aprovar`) — inviável no Spaces: não há terminal e o disco some.

## Desenho

### Repositório de contribuições

- Repositório **privado** separado (sugestão de nome: `RAG-Concurso-TI-contribuicoes`), criado pelo dono.
- Cada envio é uma pasta nova em `contribuicoes/<id>/`, com:
  - `conteudo.pdf`, `conteudo.txt` ou `conteudo.md` (a anotação vira `conteudo.md`);
  - `meta.yaml`: `id`, `tipo` (`arquivo` | `anotacao`), `titulo`, `autor_ou_fonte`, `link` (opcional),
    `licenca` (opcional, texto livre), `observacao` (opcional), `enviado_por` (nome opcional que o visitante quiser
    dar), `enviado_em`, `declaracao_direitos: true`.
- `id`: inteiro único gerado no envio, usado como `doc_id` (faixa a partir de 1000, para nunca colidir com os DOCs).
- O PR tem título `Contribuição: <título>` e, no corpo, os metadados, até ~3000 caracteres do texto extraído (para
  revisar sem baixar o arquivo) e uma lista de conferência para o dono (conteúdo útil, direitos, sem dados pessoais).

### Envio (servidor)

- `POST /api/contribuicoes` (multipart): campos do `meta.yaml` + `arquivo` **ou** `texto` (anotação, Markdown).
- Validações antes de abrir o PR:
  - exatamente um entre arquivo e texto; título obrigatório; declaração de direitos obrigatória;
  - tipos aceitos: `.pdf`, `.txt`, `.md`; tamanho até 10 MB; anotação até 20 000 caracteres;
  - PDF precisa ter texto extraível (escaneado sem texto é recusado com explicação);
  - limite de 3 envios por hora por IP (429).
- Cria branch, commit com a pasta e PR pela API REST do GitHub, com o token do servidor.
- Configuração: `CONTRIBUICOES_REPO` (ex.: `RafaelBorges22/RAG-Concurso-TI-contribuicoes`) e
  `CONTRIBUICOES_TOKEN` (token *fine-grained* só desse repositório: Contents e Pull requests, leitura e escrita).
  Sem os dois, a funcionalidade fica desligada (rota responde 404 e a interface esconde o item).
- Falha do GitHub vira 502 com mensagem genérica; o token nunca aparece no `detail` nem no log.
- `GET /api/config` ganha `aceita_contribuicoes: bool`.

### Aba "Contribuir" (interface) — pedido do dono

- Item **"Contribuir"** na barra lateral, rota `/contribuir`. A página explica o processo e tem o formulário de envio.
- O passo a passo fica sempre visível, mesmo quando o envio está desligado (sem `CONTRIBUICOES_*`): nesse caso o
  formulário dá lugar a um aviso de que o envio não está disponível neste site.
- Conteúdo do guia, em linguagem simples:
  1. **O que é bem-vindo:** resumos, anotações, mapas mentais em texto, artigos com licença aberta, documentação
     oficial que permita reprodução — sobre os temas do concurso.
  2. **O que não é aceito:** material pago ou de cursos, livros, provas com marca d'água, conteúdo copiado sem
     permissão, dados pessoais, PDF escaneado sem texto.
  3. **Formatos e limites:** PDF, TXT ou Markdown até 10 MB, ou uma anotação escrita na hora (até 20 000
     caracteres); até 3 envios por hora.
  4. **Como enviar:** preencha título e autor ou fonte, anexe o arquivo ou escreva a anotação, marque a declaração
     de direitos e envie.
  5. **O que acontece depois:** o material vai para análise do responsável; se aprovado, entra na base na próxima
     atualização do site e passa a aparecer nas respostas do chat com o crédito (título e autor ou fonte); se não for
     aprovado, simplesmente não entra (o visitante não recebe aviso, porque o envio é anônimo).
  6. **Crédito e privacidade:** o crédito usa o autor ou a fonte informados; o nome de quem enviou é opcional;
     IP e identificador do navegador não são guardados com o envio.
- Um diagrama simples do fluxo (enviar → análise → aprovado entra na base / recusado não entra), feito em HTML/CSS
  ou SVG inline, no tema escuro do site.
- Formulário: escolha entre arquivo e anotação; título; autor ou fonte; link; licença; observação; nome opcional;
  caixa obrigatória "Tenho direito de compartilhar este conteúdo, ou ele tem licença aberta".
- Depois do envio: "Recebido! O material vai ser analisado antes de entrar na base." Sem link do PR (o repositório
  é privado).

### Aprovação → base

- O dono revisa no GitHub e faz merge ou fecha o PR.
- No repositório de contribuições, um workflow no push da `main` dispara o workflow `imagem.yml` do repositório
  principal (token do dono com permissão de Actions no repositório principal, guardado como segredo do repositório de
  contribuições).
- O `imagem.yml` faz checkout também do repositório de contribuições (token só de leitura, segredo do repositório
  principal) para uma pasta no contexto do build; o Dockerfile copia essa pasta; o `rag ingest` a lê.
- Uso local: o dono pode clonar o repositório de contribuições e apontar `CONTRIBUICOES_DIR` para ele.

### Ingestão das contribuições

- `CONTRIBUICOES_DIR` (opcional). Para cada `contribuicoes/<id>/` com `meta.yaml` válido:
  - lê o conteúdo (PDF por página; TXT/MD como página única, dividido por parágrafos);
  - cria o documento com `doc_id = id`, `tema = "Contribuição: <título>"`, prioridade `M`;
  - trechos com `secao` = autor ou fonte;
  - participa da mesma passagem que os DOCs (inclusive do cálculo do que foi removido) e do mesmo controle por hash.
- Pasta com `meta.yaml` inválido ou conteúdo ilegível: erro no relatório do ingest, sem derrubar o resto.

### Citações e filtros

- Citação de contribuição: `<título> (<autor ou fonte>), p. N`; para TXT/MD, sem página.
- Contribuições não aparecem como temas em Simulado nem em Desempenho (não têm questões). No seletor de tema do chat
  aparecem agrupadas como uma opção "Contribuições aprovadas" — **decisão do construtor**: pode ser só excluí-las
  do seletor, se o agrupamento complicar.

## Fica para o construtor

- Formato exato do `id` (ex.: segundos desde uma data base + 1000, ou sequência lida do repositório).
- Biblioteca/forma de chamar a API do GitHub (`httpx` já está no projeto) e nomes das branches.
- Detalhes do texto do PR e da lista de conferência.
- Dependência nova: `python-multipart` (exigida pelo FastAPI para upload).

## Respostas da revisão (decisões do construtor, marcadas para o dono conferir)

- **Atualizar o Space depois do build** (decisão do construtor): o `imagem.yml` ganha um passo final que pede ao
  Hugging Face para reconstruir o Space (API do HF, segredo `HF_TOKEN` com permissão de escrita só nesse Space, e
  `HF_SPACE` com o nome do Space). Sem os segredos o passo é pulado e o README explica o "Restart/Factory rebuild"
  manual. Isso vale também para pushes comuns na `main`, não só para contribuições.
- **Repositório principal e imagem são públicos** (já decidido). O checkout do repositório de contribuições no
  `imagem.yml` é condicional: sem o segredo `CONTRIBUICOES_TOKEN_LEITURA` (forks, primeiros builds) o build segue sem
  contribuições. O workflow só roda em `push` na `main` e `workflow_dispatch`, nunca em PR. O cache do build só
  contém material já aprovado, que de qualquer forma vai para a imagem pública.
- **IP atrás do proxy** (decisão do construtor): no modo público o `rag servir` já confia em `X-Forwarded-For`; o
  limite de envios fica em memória e zera quando o Space reinicia — aceitável para frear abuso casual.
- **`doc_id` estável**: o `id` fica gravado no `meta.yaml`, então é o mesmo em todos os builds.
- **Dono edita o PR antes do merge** (decisão do construtor): o `meta.yaml` e o conteúdo mesclados são a verdade; a
  ingestão revalida só o formato (campos obrigatórios, tipo de arquivo), não a declaração de direitos.
