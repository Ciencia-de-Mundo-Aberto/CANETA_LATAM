# Como contribuir

A CANETA é feita em público. Erros, ideias e críticas são bem-vindos: "erro é estado, não pecado".

- **Problemas e sugestões:** abra uma *issue*. Diga o que aconteceu, o que esperava e, se puder, anexe um checkpoint `.caneta` sem dados sensíveis.
- **Código:** abra um *pull request* pequeno e focado, com testes. Antes de enviar, rode:

  ```bash
  uv sync
  uv run ruff check src tests scripts
  uv run pytest
  ```

- **Traduções:** os textos da interface ficam em `src/caneta/locales/{pt_BR,es,en}.json`, e os prompts em `src/caneta/prompts/*.md`.
- **Revistas:** a lista é gerada do DOAJ e não se edita à mão. Se falta uma revista gratuita, o caminho é ela entrar ou se corrigir no [DOAJ](https://doaj.org). Veja [docs/indicacao-de-revistas.md](docs/indicacao-de-revistas.md).
- **Comparação de textos:** palavras que dizem o mesmo em português, espanhol e inglês ficam em `src/caneta/data/journals/language.json`. Depois de mudar, rode a medida descrita nos docs.
- **Princípios:** leia o [MANIFESTO](MANIFESTO.md). Mudanças que tornem a CANETA dependente de serviços fechados, ou que gerem dados bibliográficos com IA, não serão aceitas.

Toda contribuição substantiva recebe crédito pelo nome. O código é AGPL-3.0, e os textos são CC BY 4.0.
