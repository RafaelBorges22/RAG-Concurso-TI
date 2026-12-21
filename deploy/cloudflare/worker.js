// Cloudflare Worker na frente da Function URL do Lambda: dá ao site um endereço *.workers.dev (ou um domínio
// próprio, mais tarde) e repassa cada requisição sem mudar nada além do X-Forwarded-For.
//
// Variáveis do Worker (Settings → Variables and Secrets):
//   ORIGEM = a URL da função, ex.: https://xxxx.lambda-url.us-west-2.on.aws
//   SEGREDO_ORIGEM (tipo Secret) = o mesmo valor de SEGREDO_ORIGEM na função; sem ele a função responde 403.
//
// IP do visitante: o Worker põe o IP real (CF-Connecting-IP) no X-Forwarded-For e a Function URL acrescenta à
// direita o IP do Cloudflare. Por isso a função usa PROXIES_CONFIAVEIS=2 (o segundo valor a partir da direita).
export default {
  // Cron Trigger (Settings → Triggers → Cron Triggers: */5 * * * *): chama a função a cada 5 minutos para ela não
  // esfriar. Uma função fria leva minutos na 1ª pergunta (imagem de 1 GB, torch, modelo e índice).
  async scheduled(_evento, env, ctx) {
    if (!env.ORIGEM) return;
    const destino = new URL("/api/config", new URL(env.ORIGEM).origin);
    ctx.waitUntil(fetch(destino, { headers: { "X-Segredo-Origem": env.SEGREDO_ORIGEM ?? "" } }));
  },

  async fetch(request, env) {
    if (!env.ORIGEM) return new Response("Falta a variável ORIGEM no Worker.", { status: 500 });
    const url = new URL(request.url);
    // O destino sai sempre da origem fixa: um caminho como "//outro-site.com/x" não pode trocar o servidor.
    const origem = new URL(env.ORIGEM);
    const destino = new URL(origem.origin);
    destino.pathname = url.pathname.replace(/^\/+/, "/");
    destino.search = url.search;
    if (destino.origin !== origem.origin) return new Response("Requisição inválida", { status: 400 });
    const cabecalhos = new Headers(request.headers);
    cabecalhos.delete("Host");
    cabecalhos.set("X-Forwarded-For", request.headers.get("CF-Connecting-IP") ?? "");
    cabecalhos.set("X-Segredo-Origem", env.SEGREDO_ORIGEM ?? "");
    return fetch(destino, {
      method: request.method,
      headers: cabecalhos,
      body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
      redirect: "manual",
    });
  },
};
