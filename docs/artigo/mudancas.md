# O que mudou no artigo

Comparação entre o manuscrito de outubro de 2026 (PDF de 23 páginas) e a versão de 30 de dezembro de 2026. A revisão
foi feita com um assistente de IA externo à CANETA. A tese, a ordem dos argumentos e o relato pessoal foram mantidos.
**Nenhuma destas mudanças passou ainda pela conferência dos autores.**

## Erros corrigidos

| Onde | Antes | Agora |
|:--|:--|:--|
| Referências e 3.2 | Jabur & Schmidt (2024) | Schmidt (2024). Julia Jabur assina a ilustração, não o texto |
| 3.2 | Larivière e Gingras "sem informações sobre o controle de diferenças" | O estudo compara artigos idênticos, o que controla o valor do artigo. A Seção 9 já dizia isso; as duas se contradiziam |
| 1 | LeapSpace para "todas as instituições brasileiras de ensino superior" | "Disponibilizado no Brasil pela CAPES". A página citada não diz "todas" |
| 6, tabela | LeapSpace "disponível desde o 1.º trimestre de 2026" | "Anunciado para" essa data. É o que diz o comunicado, de novembro de 2025 |
| 7 | Estudo "encomendado pela Science Europe e pela cOAlition S" | Encomendado pela cOAlition S, com apoio da Science Europe |
| 2.1 | A capacidade de formação "não encontra paralelo na região" | Frase retirada. Hostins (2006) fala em modelo próprio, comparado com Argentina, Chile e Uruguai, e não vai tão longe |
| 5, 8 e referência | Versões 0.1.2, 0.1.6 e 0.1.8 para o mesmo programa | Uma só: 0.1.12. O Anexo mantém 0.1.5 e 0.1.6, usadas em outubro |
| 5 e A.7 | Endereço antigo do repositório | Endereço atual |
| 3.1 e 3.2 | Título "3.2" no meio de uma lista | Lista e título separados |
| Anexo A.7 | "[LACUNA: indicar onde o arquivo .caneta...]" | Frase retirada. O texto diz que o projeto cabe em um arquivo `.caneta`, sem dizer onde ele fica |
| Primeira página | Abstract vazio, logotipo e rodapé "ScieElo Preprints" | Abstract escrito a partir do Resumo; "Preprint em revisão" no rodapé |
| Primeira página | E-mail do primeiro autor | Só os ORCIDs, porque o repositório é público |

## Descrição do programa atualizada (Seções 5, 6 e 8)

- Por padrão, a IA aponta e pergunta. Reescrever trechos só no modo assistido, desligado de início.
- Há um quinto revisor, o leitor, também opcional.
- A lista de revistas passou de 118 para 4.741, com os dados do DOAJ de 29 de novembro de 2026. As 118 são as que têm
  template.
- A indicação compara vocabulário com o perfil da revista. O Qualis não muda a ordem.
- Sem IA, a correção gramatical depende de ligar o LanguageTool. O texto dizia que ela vinha ligada.
- Entraram a conferência automática (5.3) e a preparação para submeter (5.6).
- O PDF só é exportado quando há um programa TeX instalado.

## Texto

- O Resumo foi reescrito e agora declara o uso de IA.
- Saíram frases que falavam do próprio texto, como "não são especificadas neste resumo", "este trecho não documenta" e
  "as fontes citadas nesta revisão não permitem". As ressalvas que importam ficaram, em palavras diretas.
- Saíram repetições: o caso alemão aparecia duas vezes na Seção 2, e o estudo de Larivière e Gingras, duas na Seção 9.
- No relato pessoal (4.1), o parágrafo da lembrança está igual, menos a última frase, que ficou mais curta.
- "O DORA" e "a DORA" viraram "a DORA".

## Acrescentado

- Um parágrafo na Seção 2.2, com duas referências conferidas na página de cada instituição: a Universidade da Califórnia
  voltou a assinar com a Elsevier em 2021, e a Alemanha, em 2023.
- A seção A.8, que declara esta revisão.
- A declaração de que o trabalho não recebeu financiamento.
- Em A.3, a explicação de que a tabela conta decisões, e não apontamentos.

## Respostas dos autores em 30 de dezembro

- **Financiamento:** não houve.
- **Apontamentos:** são 93. A tabela de A.3 soma 94 porque conta decisões. O programa grava uma linha no `log.jsonl` a
  cada decisão, inclusive quando um apontamento é reaberto e decidido de novo. Qual delas se repetiu só se vê no arquivo.

## O que falta

1. **Onde ficará o arquivo `.caneta` deste artigo.** Ainda sem lugar definido.
2. **As duas referências novas e a frase de A.8:** ficam?
3. **Contato para correspondência**, se quiserem um público.

Não foi possível reabrir a reportagem do Guardian (Buranyi, 2017) para conferir a margem de 36%. O número é o do
manuscrito original.

## Como gerar o PDF

`sh gerar.sh`, com o [pandoc](https://pandoc.org) e o [typst](https://typst.app) instalados. O texto está em
`artigo.md`, e as referências, em `referencias.bib`.
