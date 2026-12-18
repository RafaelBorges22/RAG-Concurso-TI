# Repositório de contribuições

Este é o repositório privado que recebe o material enviado pelos visitantes do RAG Concursos. Cada envio do site
vira um Pull Request com uma pasta `contribuicoes/<id>/`:

- `meta.yaml`: título, autor ou fonte, link, licença, observação, nome opcional de quem enviou e data;
- `conteudo.pdf`, `conteudo.txt` ou `conteudo.md`: o material.

A descrição do PR mostra o começo do texto e uma lista de conferência.

## Como aprovar

- **Merge** = aprovado. O workflow `Atualizar o site` dispara o build da imagem do site, que baixa o que está na
  `main` daqui, reindexa e reinicia o Space.
- **Close** = recusado. Nada entra na base.
- Para tirar uma contribuição que já entrou, apague a pasta dela na `main` (ou reverta o PR).

Você pode editar o `meta.yaml` ou o conteúdo no próprio PR antes do merge (corrigir título, autor, licença).

## Preparação (uma vez)

1. Copie `disparar-build.yml` para `.github/workflows/` deste repositório.
2. Crie o segredo `DISPARO_TOKEN` aqui (veja o README do site, seção "Contribuições de visitantes").
