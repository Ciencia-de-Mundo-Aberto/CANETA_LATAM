# Indicação de revistas

Como a CANETA escolhe as revistas que sugere, de onde vêm os dados e como medir se a sugestão acerta. O aplicativo
e a página web usam os mesmos dois arquivos e fazem a mesma conta.

## Os dados

`src/caneta/data/journals/list.json` é gerado por `scripts/update_journals.py`, sem edição à mão.

- **Fonte:** o [CSV de revistas do DOAJ](https://doaj.org/csv). O arquivo aberto a todos tem até 30 dias de atraso em
  relação ao site.
- **Licença:** o DOAJ libera os metadados de revistas e de artigos em [CC0](https://doaj.org/terms). A citação não é
  exigida; a CANETA cita o DOAJ e a data em toda parte.
- **Quem entra:** revistas em que o DOAJ informa "não" para taxa de publicação **e** "não" para outras cobranças, com
  editora na América Latina e Caribe, na Espanha ou em Portugal, ou que aceitam textos em português ou espanhol.
- **Índice próprio:** as 118 revistas de `_INDICE_GERAL.csv` (template, escopo e Qualis) são juntadas pelo ISSN.

Cada revista tem uma situação:

| Situação | Quando | O que a tela diz |
|---|---|---|
| `doaj` | O DOAJ informa que não há taxa nem outra cobrança | Gratuita, conferida no DOAJ em tal data |
| `journal` | Fora do DOAJ; o site da revista diz que é gratuita | A própria revista diz que é gratuita |
| `unconfirmed` | Já esteve no DOAJ e não está mais, ou o DOAJ não informa | Gratuidade não confirmada |
| `charges` | O DOAJ informa cobrança | Nunca é sugerida; se já foi escolhida, a CANETA avisa |

## A comparação

1. O texto vira uma lista de palavras. Palavras vazias e palavras de qualquer resumo ("objetivo", "resultados") saem.
2. `language.json` leva as grafias do português, do espanhol e do inglês a uma forma só (educação, educación,
   education) e junta palavras diferentes que dizem o mesmo (água, water).
3. Cada revista tem um perfil: palavras da ficha no DOAJ e, quando há, dos artigos que ela publicou.
4. A nota é a semelhança entre o texto e o perfil. **O Qualis e as citações não entram na nota.**
5. Abaixo do corte mínimo, a CANETA diz que não achou revista próxima.

## Gerar a lista e medir

Precisa de internet. O segundo comando faz um pedido por revista ao DOAJ, a menos de dois por segundo, e guarda as
respostas em `build/`; se parar no meio, continua de onde estava.

```bash
curl -L -o build/doaj.csv https://doaj.org/csv        # ou use um CSV já baixado, com a data dele
uv run python scripts/collect_articles.py --csv build/doaj.csv --csv-date AAAA-MM-DD \
    --out build/articles.jsonl --test-set 300 --test-out build/abstracts.jsonl
uv run python scripts/update_journals.py --csv build/doaj.csv --csv-date AAAA-MM-DD --articles build/articles.jsonl
uv run python scripts/evaluate_suggestions.py --tests build/abstracts.jsonl --articles build/articles.jsonl \
    --csv build/doaj.csv --csv-date AAAA-MM-DD --json build/medida.json
```

Para medir também modelos de semelhança de significado, instale `sentence-transformers` e `model2vec` num ambiente à
parte e acrescente `--models all`. Os resumos de teste são artigos reais e nunca entram no perfil da revista.

## A página web

`web/` tem a página estática em português, espanhol e inglês. O texto da pessoa não sai do navegador: a página só
baixa a lista e as regras de texto do próprio site, e a política de segurança dela bloqueia qualquer outro endereço.

```bash
uv run python scripts/build_site.py            # monta build/site
python -m http.server -d build/site            # abra http://localhost:8000
```

O fluxo [`page.yml`](../.github/workflows/page.yml) refaz a lista e a página toda semana. Ele só publica quando duas
coisas estão ligadas no GitHub:

1. **Settings → Pages → Source:** GitHub Actions.
2. **Settings → Secrets and variables → Actions → Variables:** `CANETA_PAGE` com o valor `on`.
