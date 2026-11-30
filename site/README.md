# Site de diagramas — PAPERWORLDS

Árvore navegável + Mermaid no navegador.

## Local

```bash
cd site
npx --yes serve public -p 3000
```

Abra http://localhost:3000

## Vercel

Na raiz desta pasta `site/`:

```bash
npm i -g vercel
vercel
```

Ou no dashboard: importe o repositório e defina **Root Directory** = `site`, **Output** = `public` (static).

Conteúdo vem de `public/data/content.json`, gerado a partir de `docs/diagramas/*.md`.
