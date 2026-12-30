# khi121456.github.io

## Licitações para MEI

Página em `licitacoes/` com as licitações abertas em Goiás no [PNCP](https://pncp.gov.br) em que um MEI pode entrar.

- `licitacoes/coletor.py`: robô que lista os editais abertos e lê os itens dos novos ou alterados.
- `.github/workflows/licitacoes.yml`: roda o robô a cada meia hora e grava o resultado no branch `dados`. O estado buscado é definido aqui (`--ufs GO`).
- `licitacoes/regras.js`: filtro e nota de cada licitação.
- `licitacoes/index.html`: a página.

Testes: `cd licitacoes && python3 -m unittest && node --test`

Para ver localmente: `python3 licitacoes/coletor.py /tmp/dados --minutos 3 --ufs GO`, copie
`/tmp/dados/licitacoes.json` para `licitacoes/dados.json` e rode `python3 -m http.server`.
