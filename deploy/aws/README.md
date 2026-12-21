# Site público no AWS Lambda

O site público roda num **AWS Lambda** (a mesma imagem Docker do compose) e lê o material do **Neon**. Uma pergunta
paga só os segundos em que está sendo respondida; parado, não custa nada. Dentro da cota permanente do Lambda
(1 milhão de requisições e 400 000 GB-segundos por mês) o custo fica em centavos: o que se paga é o armazenamento da
imagem no ECR (~US$ 0,10 por GB por mês) e, se houver muito tráfego, a saída de dados.

```mermaid
flowchart LR
    G["push na main"] --> A["GitHub Actions"]
    A -- "imagem" --> E[("ECR")]
    A -- "rag ingest" --> N[("Neon")]
    A -- "atualiza" --> L["Lambda + Function URL<br/>(modo público)"]
    E --> L
    L -- "só leitura (rag_publico)" --> N
    V["🌐 visitantes"] --> L
```

Faça tudo na **mesma região do Neon** (veja no painel do Neon; `AWS US East 1` = `us-east-1`). Assim a imagem e o
banco ficam perto da função e a transferência entre eles é grátis. Nos arquivos desta pasta, troque `SUA_CONTA` pelo
número da conta AWS (12 dígitos, no canto superior direito do console) e `SUA_REGIAO` pela região.

## 1. Conta e alerta de gastos

1. Crie a conta em [aws.amazon.com](https://aws.amazon.com). Contas novas começam no plano *Free* (créditos por até
   6 meses); para o site continuar no ar depois disso, passe para o plano *Paid* em *Billing → Plans*. As cotas
   permanentes do Lambda continuam valendo nele.
2. Em **Billing → Budgets → Create budget**, crie um orçamento mensal de **US$ 2** com aviso por e-mail. O orçamento
   não bloqueia nada, só avisa; o teto de verdade é o limite de execuções simultâneas (passo 5).

## 2. Repositório da imagem (ECR)

1. **ECR → Create repository**, na mesma região da função: privado, nome `rag-concurso-ti`. Se usar outro nome,
   crie no GitHub a variável `AWS_ECR_REPOSITORIO` com ele e troque o nome também em `permissoes-github.json`.
2. No repositório, **Lifecycle policy → Create rule → JSON** e cole `ecr-ciclo-de-vida.json`: só as 3 imagens mais
   novas ficam guardadas (cada push cria uma de ~1 GB).

## 3. Acesso do GitHub (OIDC, sem chave guardada)

1. **IAM → Identity providers → Add provider**: *OpenID Connect*, URL `https://token.actions.githubusercontent.com`,
   audience `sts.amazonaws.com`.
2. **IAM → Policies → Create policy → JSON**: cole `permissoes-github.json` (com conta e região trocadas). Nome:
   `rag-deploy-github`. Ela só deixa enviar imagens para `rag-concurso-ti` e atualizar a função `rag-concurso-ti`.
3. **IAM → Roles → Create role → Custom trust policy**: cole `confianca-github.json` (com a conta trocada), anexe a
   política `rag-deploy-github` e dê o nome `rag-deploy-github`. Só a branch `main` deste repositório pode usá-lo.
   O GitHub manda o `sub` com os IDs numéricos do dono e do repositório
   (`repo:RafaelBorges22@163860887/RAG-Concurso-TI@1499799581:ref:refs/heads/main`); a forma só com nomes
   (`repo:RafaelBorges22/RAG-Concurso-TI:...`) é recusada com "Not authorized to perform sts:AssumeRoleWithWebIdentity".
4. No GitHub, em *Settings → Secrets and variables → Actions → Variables*, crie:
   - `AWS_ROLE_ARN` = o ARN do papel (`arn:aws:iam::SUA_CONTA:role/rag-deploy-github`);
   - `AWS_REGION` = a região (ex.: `us-east-1`).
5. Em *Actions → Imagem Docker → Run workflow*, rode o workflow uma vez: ele envia a primeira imagem ao ECR (e ingere
   o material no Neon, se o segredo `DATABASE_URL_INGESTAO` já existir).

## 4. A função

1. **Lambda → Create function → Container image**: nome `rag-concurso-ti`, imagem `rag-concurso-ti` do ECR (a tag é
   o SHA do commit), arquitetura **x86_64** (no console novo, deixe a chave *Arquitetura ARM64* desligada). Com
   arm64, a função falha em milissegundos com `Extension.LaunchError` e a arquitetura não muda depois: é preciso
   recriar a função.
2. Em **Configuration → General configuration**: memória **2048 MB**, timeout **2 min**.
3. Em **Configuration → Environment variables**:

   | Variável | Valor |
   |---|---|
   | `DATABASE_URL` | URL do Neon com o usuário `rag_publico` (criado por `rag criar-papel-publico`) |
   | `MODO_PUBLICO` | `true` |
   | `LIMITE_PERGUNTAS_POR_MINUTO` | `10` |
   | `LIMITE_ESCRITAS_POR_MINUTO` | `30` |
   | `HOME` | `/tmp` (o resto do disco do Lambda é só leitura) |
   | `GROQ_MODEL` | `openai/gpt-oss-120b` (o modelo que aparece como padrão para os visitantes) |
   | `GROQ_API_KEY` | opcional: a sua chave. Com ela, quem não tem chave usa a sua até a cota acabar; o site avisa |

4. Em **Configuration → Function URL → Create**: *Auth type* **NONE**, *Invoke mode* **BUFFERED**. O endereço que
   aparece é o do site.
5. Em **Configuration → Concurrency**, reserve **2** execuções simultâneas: é o teto de gasto, nem um abuso passa
   disso. Contas novas costumam ter limite total de 10 e o console pode recusar a reserva; nesse caso o limite da
   conta já serve de teto.
6. No GitHub, crie a variável `AWS_LAMBDA_FUNCAO` = `rag-concurso-ti`. A partir daí, cada push na `main` monta a
   imagem, ingere no Neon e atualiza a função.

## 5. Endereço amigável (opcional, Cloudflare Workers)

A Function URL não aceita domínio próprio. Um Worker gratuito do Cloudflare (`deploy/cloudflare/worker.js`) fica na
frente dela e dá um endereço como `rag-concurso.SEU-USUARIO.workers.dev`:

1. **Cloudflare → Workers & Pages → Create → Start with Hello World**, nome `rag-concurso`, **Deploy**.
2. **Edit code**: troque o conteúdo pelo de `deploy/cloudflare/worker.js` e clique em **Deploy**.
3. **Settings → Variables and Secrets → Add**: `ORIGEM` = a URL da função (sem barra no fim) e `SEGREDO_ORIGEM`
   (tipo *Secret*) = um texto aleatório longo, por exemplo gerado por
   `py -c "import secrets; print(secrets.token_urlsafe(32))"`.
4. Na função Lambda, adicione `SEGREDO_ORIGEM` com o mesmo valor e `PROXIES_CONFIAVEIS` = `2`. Com o segredo, a URL
   do Lambda chamada direto responde 403: só o Worker entra, e o IP do visitante que ele repassa é confiável. Sem
   `PROXIES_CONFIAVEIS=2`, o limite por IP valeria para todos os visitantes juntos.
5. Perguntas respondidas com a chave do dono têm um teto total por hora (`LIMITE_CHAVE_DO_SITE_POR_HORA`, padrão 200
   por instância): acima dele, o site pede a chave pessoal.
6. **Settings → Triggers → Cron Triggers → Add**: `*/5 * * * *`. O Worker chama a função a cada 5 minutos para ela
   não esfriar: fria, a 1ª pergunta passa de 2 minutos (imagem de 1 GB, torch, modelo e índice). Custo dentro da
   cota gratuita do Lambda (~2 mil GB-s por mês de 400 mil).

## Conferir

- `https://SEU-ENDERECO.lambda-url.SUA_REGIAO.on.aws/api/config` deve mostrar `"modo_publico":true`.
- A primeira visita depois de um tempo parado leva uns 30–60 s (o Lambda carrega o modelo e o Neon acorda); as
  seguintes respondem logo.
- Erros e tempos ficam em **CloudWatch → Log groups → /aws/lambda/rag-concurso-ti**. A senha do banco não aparece
  nos logs.
- `403 Forbidden` na Function URL: confira em **Configuration → Permissions → Resource-based policy** se há
  permissão pública para `lambda:InvokeFunctionUrl` e `lambda:InvokeFunction` (o console cria as duas ao escolher
  *Auth type NONE*).

## Limites

- Envios na aba Contribuir: até 4 MB por arquivo (a requisição inteira do Lambda tem de caber em 6 MB).
- O limite de perguntas por IP vale por execução simultânea; com a concorrência reservada em 2, o total fica no máximo
  em dobro.
