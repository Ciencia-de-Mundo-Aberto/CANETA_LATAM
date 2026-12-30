---
title: "CANETA: uma alternativa aberta e soberana para a escrita científica latino-americana diante do LeapSpace"
author:
  - Lucas Gouveia Omena Lopes
  - Luana Marina de Castro Mendonça
lang: pt-BR
bibliography: referencias.bib
---

# Resumo

O Brasil forma mestres e doutores em escala, mas o destino dado ao trabalho desses pesquisadores e a forma como ele é avaliado direcionam a publicação e o acesso a editoras comerciais estrangeiras. O Estado paga para publicar e para ler, e os acordos da Coordenação de Aperfeiçoamento de Pessoal de Nível Superior (CAPES) para 2026–2028, de cerca de R$ 1 bilhão, consolidam esse modelo. Em 2026, a CAPES também disponibilizou o LeapSpace, o ambiente de inteligência artificial (IA) da Elsevier. Este artigo apresenta uma alternativa: a CANETA (Central de Assistência e Navegação para Escrita de Textos Avançados), um assistente de escrita científica de código aberto (AGPL-3.0), executado no computador do autor. A CANETA trabalha uma seção por vez, com revisores independentes que precisam citar literalmente o trecho que comentam. As citações sugeridas vêm de fontes abertas, como a SciELO, o Directory of Open Access Journals (DOAJ) e LA Referencia, e a IA não gera dados bibliográficos. A ferramenta sugere revistas de acesso aberto diamante e funciona com o provedor de IA que o autor escolher, pago, gratuito ou local, ou sem nenhum. Cada chamada de IA fica registrada. O artigo discute a avaliação da pesquisa, do produtivismo à classificação de artigos por citação; compara a CANETA com o LeapSpace; trata da SciELO como infraestrutura soberana; e expõe as limitações da ferramenta, que ainda não passou por avaliação empírica. O próprio texto foi revisado com IA, e esse uso está declarado em anexo.

**Palavras-chave:** escrita científica; software livre; acesso aberto diamante; SciELO; inteligência artificial; soberania científica.

# Abstract

Brazil trains master's and doctoral graduates at scale, but where their work ends up, and how it is assessed, steers publication and access towards foreign commercial publishers. The State pays to publish and to read, and the 2026–2028 agreements signed by CAPES, the Brazilian federal agency for graduate education, worth about R$ 1 billion, consolidate this model. In 2026, CAPES also made LeapSpace, Elsevier's artificial intelligence (AI) workspace, available in the country. This article presents an alternative: CANETA (Central de Assistência e Navegação para Escrita de Textos Avançados), an open-source scientific writing assistant (AGPL-3.0) that runs on the author's own computer. CANETA works on one section at a time, with independent reviewers that must quote the exact passage they comment on. Suggested citations come from open sources, such as SciELO, the Directory of Open Access Journals (DOAJ) and LA Referencia, and the AI does not generate bibliographic data. The tool suggests diamond open access journals and works with the AI provider the author chooses, paid, free or local, or with none at all. Every AI call is logged. The article discusses research assessment, from productivism to the classification of articles by citations; compares CANETA with LeapSpace; addresses SciELO as sovereign infrastructure; and sets out the limitations of the tool, which has not yet undergone empirical evaluation. The text itself was revised with AI, and this use is declared in an appendix.

**Keywords:** scientific writing; free software; diamond open access; SciELO; artificial intelligence; scientific sovereignty.

# 1 Introdução

A América Latina forma pesquisadoras e pesquisadores capazes de transformar a sociedade e paga mais de uma vez pelo que produzem. A pesquisa costuma ser financiada com recursos públicos. A publicação em editoras comerciais envolve trabalho de escrita, avaliação e edição sem remuneração direta e, muitas vezes, cessão de direitos. Depois, o Estado paga de novo para ler os resultados ou para publicá-los em acesso aberto. No Brasil, esse ciclo ganhou escala com os acordos firmados pela CAPES com Elsevier, Springer Nature e ACM para 2026–2028, que somam cerca de R$ 1 bilhão, ou 215 milhões de dólares [@feitosa2025; @schmidt2026; @springer2026]. A concentração da publicação científica em grandes editoras já vinha crescendo com o meio digital [@lariviere2015].

A gota d'água foi o LeapSpace, ambiente de inteligência artificial da Elsevier [@elsevier2025], disponibilizado no Brasil pela CAPES [@ipen2026]. Paga-se para publicar, para ler e, agora, pela ferramenta que lê pelo pesquisador.

Este artigo tem dois objetivos. O primeiro é discutir como a métrica da produção científica se liga a esse problema. A hipótese, desenvolvida nas Seções 2 e 3, é que a forma como a pós-graduação brasileira mede a produção pode direcionar pesquisadores às revistas das grandes editoras e que a nova classificação de artigos por citação não rompe essa lógica. Métricas de periódicos, como o fator de impacto, são inadequadas para julgar a pesquisa individual [@dora2012; @seglen1997]. O segundo objetivo, central neste texto, é apresentar uma resposta prática: a CANETA, um assistente de escrita científica aberto, executado no computador do autor e baseado em fontes abertas e em revistas de acesso aberto diamante, gratuitas para quem lê e para quem publica (Seções 5 e 6).

A CANETA [@caneta2026] e o livro *Aprendizado de Mundo Aberto em Poços de Petróleo* [@lopes2026] fazem parte da mesma prática de publicação aberta. O manifesto que acompanha a ferramenta estende essa prática à escrita de artigos, à inteligência artificial e à soberania latino-americana.

O texto está organizado da seguinte forma:

- a Seção 2 resume o destino do investimento público e os rompimentos internacionais com grandes editoras;
- a Seção 3 discute a métrica, o produtivismo, a Declaração de São Francisco (DORA) e o Qualis por artigo;
- a Seção 4 trata do LeapSpace;
- a Seção 5 descreve a CANETA;
- a Seção 6 compara as duas ferramentas;
- a Seção 7 discute a SciELO e o acesso aberto diamante como infraestrutura soberana;
- a Seção 8 apresenta limitações e trabalhos futuros;
- a Seção 9 traz as considerações finais e as propostas;
- o Anexo relata como a CANETA foi aplicada a este artigo e declara o uso de IA.

# 2 Pano de fundo: formar bem, pagar três vezes

## 2.1 A formação exemplar

Desde a década de 1970, os Planos Nacionais de Pós-Graduação organizaram a expansão dos cursos de mestrado e doutorado no Brasil, com agências de fomento, bolsas e avaliação periódica dos programas. @hostins2006 mostra que esse arranjo produziu um modelo próprio, distinto dos adotados por outros países latino-americanos, como Argentina, Chile e Uruguai. Formar um doutor exige anos de investimento em bolsas, infraestrutura e orientação, quase sempre custeados com recursos públicos. A questão, portanto, não é se o país deve continuar formando doutores, mas para onde vai o que essa força de trabalho produz.

## 2.2 O destino do investimento

A Figura 1 resume esse percurso. Os impostos financiam a CAPES e o CNPq, que, por sua vez, financiam bolsas e programas. O trabalho dos pesquisadores se converte em artigos, escritos, revisados e, muitas vezes, editados sem remuneração. No momento da publicação, o contrato pode prever a cessão dos direitos patrimoniais à editora ou apenas uma licença; em alguns modelos, os autores mantêm esses direitos. A editora cobra do sistema público por três vias: a assinatura, para ler; a taxa de processamento de artigos (APC), para publicar em acesso aberto; e a licença de produtos derivados, como bases de dados e, mais recentemente, ferramentas de IA.

![Figura 1: O funil do investimento público em pesquisa. À esquerda, o percurso do trabalho: da formação exemplar à recompra da propriedade intelectual como produto pago. À direita, o fluxo do dinheiro público, dos impostos à editora. A margem indicada é a margem operacional ajustada do grupo RELX em 2024 [@relx2025]. Os acordos da CAPES para 2026–2028 somam cerca de R$ 1 bilhão [@schmidt2026].](figuras/figura-1-funil.png)

O mercado é concentrado. @lariviere2015 analisaram 45 milhões de documentos da Web of Science, de 1973 a 2013. Em 2013, as cinco editoras com mais artigos respondiam por mais da metade dos documentos indexados; nas ciências sociais, por cerca de 70%. A concentração cresceu sobretudo depois da digitalização, justamente quando caiu o custo de distribuir o conteúdo.

O negócio também é rentável. O grupo RELX, controlador da Elsevier, reportou margem operacional ajustada de 33,9% em 2024 [@relx2025]. Segundo @buranyi2017, em 2010 a divisão científica da Elsevier teve margem de cerca de 36%, superior às de Apple, Google e Amazon naquele ano. Os dois números medem coisas um pouco diferentes, o grupo inteiro e uma divisão, e não formam uma série. Mostram, porém, a ordem de grandeza: cerca de um terço da receita vira lucro operacional. Um país que forma doutores com recursos públicos e depois paga para ler e publicar parte do que eles produziram corre o risco de ceder os direitos e pagar de novo pelo acesso.

Sistemas de pesquisa de países com mais recursos já disseram "não" a esse arranjo:

- **França, 2018.** O consórcio Couperin decidiu não renovar o contrato nacional com a Springer Nature após o fracasso das negociações sobre o preço [@kwon2018].
- **Alemanha, 2018.** Sem acordo com a Elsevier no âmbito do Projekt DEAL, a negociação nacional alemã, muitas instituições perderam acesso aos novos artigos da editora. @fraser2023 encontraram alguma redução na disposição de publicar em revistas da Elsevier, mas pouco efeito sobre a capacidade de citar seus artigos.
- **Universidade da Califórnia, 2019.** A universidade não renovou as assinaturas com a Elsevier, que não aceitou a meta de acesso aberto universal [@uc2019].
- **Instituto de Tecnologia de Massachusetts (MIT), 2020.** O MIT encerrou as negociações com a Elsevier por falta de uma proposta compatível com seus princípios para contratos com editoras [@mit2020].

Dizer "não" fez parte da negociação. A Universidade da Califórnia voltou a assinar com a Elsevier em 2021, e a Alemanha, em 2023, nos dois casos em acordos que incluem a publicação em acesso aberto [@uc2021; @deal2023].

# 3 A métrica que captura

Se o destino do investimento fosse apenas uma escolha de compra, bastaria renegociar contratos. No entanto, ele também é sustentado pela forma de medir. Quando programas, bolsas e carreiras são avaliados pelo prestígio das revistas, é plausível, como hipótese, que os pesquisadores respondam publicando nas revistas que a métrica favorece, entre as quais podem estar, em boa parte, as das grandes editoras.

## 3.1 Efeito Mateus e produtivismo

@merton1968 chamou de Efeito Mateus o mecanismo pelo qual o reconhecimento se acumula entre aqueles que já são reconhecidos. No Brasil, a Bolsa de Produtividade em Pesquisa (PQ) do CNPq é uma aproximação desse reconhecimento. @wainer2013 encontraram correlações entre o nível da bolsa e medidas bibliométricas em todas as grandes áreas, e @guedes2015 mostraram que a distribuição das bolsas, sobretudo nos níveis mais altos, é marcada pela desigualdade de gênero. Correlação não prova acúmulo, e nada disso implica má-fé de quem avalia. O que esses estudos indicam é que a bolsa e as métricas andam juntas.

A consequência desse quadro é o produtivismo acadêmico. @sguissardi2018 descrevem a intensificação do trabalho docente sob um modelo de avaliação que supervaloriza a quantidade, e @bianchetti2014 documentam seus efeitos sobre as condições de vida e de trabalho dos pesquisadores. Entre os sintomas estão:

- o fatiamento de estudos em várias publicações, ou *salami slicing* [@smolcic2013];
- a desvalorização da extensão, das patentes e da produção técnica;
- a colonização temática, pela qual problemas considerados "regionais demais" perdem espaço diante da agenda das revistas internacionais [@vessuri2014];
- o sofrimento psíquico na pós-graduação [@evans2018; @glatz2022].

## 3.2 A DORA e o Qualis por artigo

A Declaração de São Francisco sobre Avaliação da Pesquisa [@dora2012] recomenda que métricas de periódicos, como o fator de impacto, não sejam usadas como substitutas da qualidade de artigos individuais nem da contribuição de um cientista. @seglen1997 já havia mostrado que o fator de impacto diz pouco sobre as citações de cada artigo, e o Manifesto de Leiden [@hicks2015] defendeu a primazia do julgamento qualitativo e a proteção da pesquisa relevante para contextos locais. Avaliar a contribuição pelo conteúdo, e não pelo endereço de publicação, dá mais espaço para que o pesquisador se dedique à qualidade e à relevância social do seu trabalho. Desde 2022, a DORA mantém um grupo de discussão sobre iniciativas nacionais e internacionais de reforma da avaliação [@dora2022].

Para 2025–2028, a CAPES anunciou a substituição do Qualis Periódicos por uma classificação com foco no artigo, com três procedimentos à escolha das áreas [@schmidt2024]:

1. o artigo recebe a classe correspondente ao desempenho bibliométrico da revista em que saiu;
2. combinam-se indicadores do próprio artigo, como citações e métricas alternativas, com critérios qualitativos sobre a revista;
3. a avaliação é qualitativa.

O primeiro procedimento contraria diretamente a recomendação da DORA, pois classifica o artigo pelo desempenho da revista. O segundo depende do uso: contraria a recomendação se as citações ocuparem o lugar da avaliação do conteúdo. O terceiro é o que mais se aproxima dela.

Trocar a métrica da revista pela citação do artigo não resolve o problema, porque a citação também carrega o prestígio da revista. @lariviere2010 compararam artigos idênticos publicados em duas revistas diferentes, o que permite controlar o valor do próprio artigo. Em média, a versão publicada na revista de maior fator de impacto recebeu cerca do dobro de citações. É um estudo observacional, que não descarta outras diferenças entre as revistas, como público e visibilidade, mas o texto era o mesmo. Contar citações por artigo, portanto, não elimina o viés da revista: herda-o. É plausível que isso reforce o incentivo a publicar em revistas pelas quais o país já paga APC e assinatura e prejudique as nacionais e as de acesso diamante. Essa hipótese ainda precisa ser testada.

# 4 LeapSpace: a gota d'água

Em novembro de 2025, a Elsevier lançou o LeapSpace, descrito pela editora como um ambiente de trabalho assistido por IA para acelerar a pesquisa [@elsevier2025]. Segundo o comunicado, a ferramenta se apoia no ScienceDirect AI e no Scopus AI e reúne mais de 100 milhões de registros da Scopus e mais de 15 milhões de artigos e livros, da Elsevier e de outras editoras. A disponibilidade comercial foi anunciada para o primeiro trimestre de 2026. Esses dados são da própria editora, e este trabalho não os conferiu em fonte independente. Em 2026, a CAPES disponibilizou a ferramenta no Brasil [@ipen2026].

O LeapSpace fecha o ciclo descrito na Seção 2. Seu acervo foi construído com trabalho cedido por autores, revisores e editores, parte deles formada com recursos públicos brasileiros. Agora ele serve de insumo a um produto de IA licenciado às mesmas instituições cujo trabalho ajudou a produzi-lo. A disputa deixa de se limitar ao acesso e passa a envolver a infraestrutura: quem controla as ferramentas com que a próxima geração buscará, lerá e sintetizará a ciência.

## 4.1 Relato pessoal

O parágrafo a seguir é um relato pessoal do primeiro autor, não um dado documentado.

Estive presente no evento em que a CAPES apresentou o LeapSpace à comunidade acadêmica. Estimo que cerca de 700 pesquisadores participavam, e recordo um tom de celebração. Na minha lembrança, a fala institucional sugeriu, em tom que interpretei como elogioso, que o representante da Elsevier merecia ser considerado membro honorário da CAPES. A cena expressa minha interpretação do problema: a agência pública que financia a formação de pesquisadores celebra como conquista um serviço de IA baseado em um acervo que inclui conhecimento produzido por pesquisadores. É uma lembrança e uma interpretação; não prova preços, condições de licença nem a composição do acervo.

Foi a gota d'água. A celebração tornou concreto o problema, mas a crítica, por si só, não muda práticas. Era preciso mostrar que a mesma promessa, uma IA que ajuda a buscar, ler e escrever sobre ciência, pode ser cumprida de forma aberta, com base em fontes abertas e no computador do próprio pesquisador. A CANETA é essa demonstração.

# 5 A CANETA

A CANETA (Central de Assistência e Navegação para Escrita de Textos Avançados) é um assistente aberto de escrita científica que acompanha o autor desde o rascunho até a submissão, uma seção por vez, com foco em revistas de acesso aberto diamante da América Latina [@caneta2026]. É um aplicativo local, que abre no navegador e roda em 127.0.0.1, distribuído com instaladores para Windows, macOS e Linux. A interface está disponível em português, espanhol e inglês. Este artigo descreve a versão 0.1.12, de dezembro de 2026, ainda em estágio alfa. O código está em <https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM>.

Um princípio orienta as funções descritas a seguir: quem escreve é o autor. Por padrão, a CANETA aponta problemas e pergunta, mas não redige. A Figura 2 contrasta esse fluxo com o do LeapSpace.

![Figura 2: Dois fluxos para a escrita científica assistida por IA. Acima, a CANETA: o material do autor e as fontes abertas, encontradas por um servidor MCP, alimentam cada seção, que passa por revisão ancorada em trechos literais e por decisão do autor até a submissão a uma revista diamante [@caneta2026]. Abaixo, o LeapSpace: o acervo formado por artigos cedidos às editoras é oferecido como plataforma de IA paga [@elsevier2025; @ipen2026].](figuras/figura-2-dois-fluxos.png)

## 5.1 Dois começos e escrita seção por seção

O autor pode começar de duas formas. Na primeira, importa um artigo pronto em .docx, .odt, .md ou .tex, ou um .zip de um projeto LaTeX com vários arquivos e um .bib. O título, os autores e o resumo são lidos do próprio documento, e o .bib forma a lista de referências. Na segunda, começa do zero e escreve uma tela por vez, com apoio de materiais próprios, como resultados, artigos, notas e PDFs, convertidos automaticamente. Nos dois casos, o trabalho é dividido em seções, e a CANETA sugere passar à próxima quando o autor resolve a atual.

## 5.2 Revisão ancorada e decisão do autor

Cada seção é revisada de forma independente por revisores com papéis distintos: um editor, que avalia clareza e estrutura; um metodólogo, que examina o rigor; e um revisor de referências, que avalia a fundamentação. Dois são opcionais: um adversário, que apresenta objeções fortes, e um leitor, que percorre o texto frase a frase e pergunta o que faltou para entender. A regra central é a ancoragem: cada apontamento deve citar literalmente um trecho da seção. Os que não citam são descartados, e o motivo fica registrado. Apontamentos sobre o mesmo problema são agrupados.

O autor decide sobre cada grupo: corrige o texto, rejeita o apontamento, com justificativa, ou o adia. Há também um modo assistido, desligado por padrão, em que a IA pode propor uma nova redação para um trecho. A proposta aparece como comparação entre o antes e o depois, só entra no texto se o autor aceitar, e as frases aceitas ficam destacadas até que ele as reescreva.

## 5.3 Fundamentação em fontes abertas

As citações e as afirmações devem se apoiar no que a CANETA encontrou ou no material do próprio autor, e não em dados bibliográficos gerados por um modelo de linguagem. A busca é feita por um servidor próprio, o latam-oa-mcp, que segue o Model Context Protocol (MCP) e também funciona fora da CANETA, com outros agentes. Sem exigir chaves de API, ele consulta:

- as revistas da SciELO, em todas as coleções;
- o DOAJ, em escala mundial, com filtro para revistas diamante;
- a LA Referencia e o Oasisbr, para teses, dissertações e artigos de repositórios.

Na introdução, a ferramenta busca literatura para cada frase e mostra o trecho da fonte que a apoia ou contraria. Nos resultados e na discussão, baixa o texto completo de trabalhos relacionados e o põe ao lado dos resultados do autor. O programa só exibe um trecho depois de encontrá-lo na fonte; dizer se ele apoia a frase é uma leitura da IA, e a escolha da citação é do autor. Isso ajuda a conferir, mas não garante exatidão.

Parte da conferência é feita por regras simples, sem IA. O programa avisa quando:

- uma frase afirma evidências sem citar fonte;
- uma citação não está na lista de referências ou uma referência nunca é citada;
- um número do resumo não aparece no corpo do texto, ou a soma de uma tabela não fecha;
- o texto menciona uma tabela ou figura que não existe;
- há palavra ou parágrafo repetido, frase cortada, sigla sem explicação ou pendência esquecida.

Quando há texto escrito com IA, chaves de citação desconhecidas são removidas, as citações que já existiam são preservadas e as lacunas são marcadas, em vez de preenchidas com referências plausíveis.

## 5.4 Escolha da revista

A CANETA indica revistas a partir de uma lista de 4.741 revistas gratuitas para leitores e autores, montada com os dados abertos do DOAJ de 29 de novembro de 2026. Dessas, 4.736 tiveram a gratuidade confirmada no DOAJ. As demais aparecem com a indicação de que a informação é da própria revista ou não foi confirmada. A lista reúne revistas da América Latina e do Caribe, da Espanha e de Portugal, além das que aceitam textos em português ou espanhol.

A sugestão compara as palavras do manuscrito com o perfil de cada revista, formado pela ficha no DOAJ e pelos artigos que ela publicou. As cinco mais próximas são exibidas com o motivo da indicação; quando nenhuma é próxima, a ferramenta diz isso. O estrato Qualis, quando conhecido, aparece ao lado e não muda a ordem. O autor pode escolher qualquer outra revista. Para 118 delas, a CANETA localiza o template no site da própria revista e o baixa no momento da escolha, sem redistribuí-lo.

## 5.5 IA opcional, substituível e registrada

O uso de IA é opcional, e o autor escolhe o provedor:

- **pago:** interfaces de linha de comando ou chaves de API de provedores comerciais;
- **gratuito:** uma conta gratuita do Codex ou, para testes, modelos abertos servidos pela NVIDIA;
- **local:** Ollama, para quem dispõe de hardware;
- **sem IA:** a CANETA continua buscando citações, indicando revistas e fazendo a conferência automática. A correção gramatical é feita pelo LanguageTool, se o autor o ligar.

Cada chamada de IA é registrada no projeto, com o provedor, o modelo e o hash do texto enviado. Quando o provedor está na nuvem, o texto da seção sai da máquina do autor. Para trabalhos sensíveis, a documentação recomenda o modo local ou o modo sem IA.

## 5.6 Preparação para submeter

Antes da submissão, uma lista mostra o que falta: limites de tamanho, resumo e palavras-chave em cada idioma, seções vazias, referências incompletas, anonimato, financiamento e conflito de interesses. O autor cola as normas da revista, e o programa lê os limites. A declaração de uso de IA é montada a partir do registro do projeto, e o autor a edita.

## 5.7 Dados locais e formatos abertos

Os manuscritos ficam no computador do autor, e o projeto inteiro pode ser salvo e retomado em um único arquivo .caneta, um pacote verificado por hash. As citações são armazenadas como dados (CSL-JSON), e os estilos (APA, ABNT, Vancouver) são aplicados automaticamente. A exportação gera:

- Word, com o template da revista e equações nativas;
- LaTeX (.zip), com o template da revista, quando disponível, um arquivo references.bib e citações em natbib;
- PDF, quando há um programa TeX instalado;
- Markdown, BibTeX e CSL-JSON.

## 5.8 Licenças

O código é distribuído sob a GNU Affero General Public License, versão 3 (AGPL-3.0). Se uma versão modificada do programa for oferecida pela rede, a seção 13 da licença exige que seus usuários possam obter, sem custo, o código-fonte correspondente. Os textos (manifesto e documentação) estão sob CC BY 4.0. A escolha é deliberada: defendemos que uma ferramenta pública não seja cercada e revendida ao mesmo sistema que a financiou.

# 6 CANETA e LeapSpace

A Tabela 1 compara as duas ferramentas. Para o LeapSpace, usamos o que a Elsevier divulgou e a notícia de sua disponibilização pela CAPES; para a CANETA, o próprio repositório. Quando as fontes não trazem um dado, a tabela diz "não divulgado nas fontes". A comparação não avalia desempenho. Trata do arranjo: quem controla a ferramenta, onde ficam os dados, de onde vêm as fontes, quem paga e quem tem acesso.

**Tabela 1:** Comparação entre CANETA e LeapSpace. Fontes: @caneta2026 para a CANETA; @elsevier2025 e @ipen2026 para o LeapSpace.

|  | CANETA | LeapSpace |
|:----------|:--------------------|:--------------------|
| Acesso | Download livre; instaladores para Windows, macOS e Linux | Produto comercial, anunciado para o 1.º trimestre de 2026; disponibilizado no Brasil pela CAPES |
| Custo | Gratuito; a IA pode ser gratuita, local ou dispensada | Pago (licença institucional); valor pago pela CAPES não divulgado nas fontes |
| Onde roda | No computador do autor | Plataforma da Elsevier |
| Dados do autor | Ficam no computador; com IA na nuvem, a seção é enviada ao provedor escolhido | Termos de uso não analisados neste trabalho |
| Fontes | SciELO, DOAJ, LA Referencia e Oasisbr, com filtro diamante, e o material do autor | Scopus (mais de 100 milhões de registros) e mais de 15 milhões de artigos e livros da Elsevier e de outras editoras |
| Modelo de IA | À escolha do autor: pago, gratuito, local ou nenhum | Tecnologia da Elsevier (IA generativa, agentes, recuperação aumentada) |
| Transparência | Registro de cada chamada de IA; apontamentos ancorados em trecho literal; código aberto | Código fechado; registro de uso não divulgado nas fontes |
| Licença | AGPL-3.0 (código) e CC BY 4.0 (textos) | Proprietária |

A CANETA não oferece todas as funcionalidades do LeapSpace. Ela não alcança o que está atrás de paywall, e seu acervo é o das fontes abertas que consulta. Sua proposta é outra: apoiar a busca, a leitura e a escrita com fontes que qualquer pessoa pode abrir e conferir, no computador do autor e sem depender de um único fornecedor. O que ela não alcança é justamente o que está fechado, e esse é o argumento para fortalecer a infraestrutura aberta, discutida a seguir.

# 7 SciELO e acesso aberto diamante como infraestrutura soberana

A CANETA só é possível porque a América Latina construiu a infraestrutura sobre a qual ela opera. A SciELO publica e indexa revistas científicas em acesso aberto há mais de 25 anos [@garcia2024; @packer2014]. Suas revistas integram um ecossistema regional do qual também fazem parte a Redalyc, a LA Referencia, o Oasisbr e centenas de revistas universitárias. O modelo diamante, gratuito para leitores e autores, foi mapeado em escala internacional no estudo encomendado pela cOAlition S, com apoio da Science Europe [@bosman2021].

Essa abertura permite à CANETA buscar, baixar e conferir artigos sem intermediários. Na prática, a ferramenta é uma camada fina sobre uma infraestrutura pública e ajuda a mostrar o valor dela. Nossa hipótese é que ferramentas abertas construídas sobre a SciELO podem aumentar o valor de publicar na plataforma, desde que sejam adotadas, tenham boa cobertura e se integrem aos fluxos editoriais.

Os acordos com editoras estrangeiras custam cerca de R$ 1 bilhão em três anos [@schmidt2026]. Não temos um número equivalente para a infraestrutura regional, e a comparação exata fica por fazer. Ainda assim, cabe a pergunta: o que parte desse valor faria se fosse destinada à profissionalização editorial, à tradução, à preservação digital, à interoperabilidade e a ferramentas abertas de busca e IA? É uma proposta, e seus custos e seu arranjo institucional precisam ser estudados.

A métrica também precisa acompanhar essa discussão. Se a avaliação de programas e a Bolsa PQ atribuírem menor valor à publicação em revistas diamante, parte dos pesquisadores tende a evitá-las, como discutido na Seção 3.

# 8 Limitações e trabalhos futuros

A CANETA está em estágio alfa, e suas limitações precisam ser explícitas. Este artigo foi produzido com o auxílio da própria CANETA; os detalhes estão no Anexo.

**Ausência de avaliação empírica.** Este artigo descreve a ferramenta, mas não mede seus efeitos sobre a qualidade dos textos, o tempo de escrita ou a taxa de aceitação. O próximo passo é um estudo com usuários que compare a escrita com e sem a CANETA e com ferramentas proprietárias.

**Cobertura das fontes.** A busca depende das APIs públicas da SciELO, do DOAJ, da LA Referencia e do Oasisbr. A Redalyc ainda não está integrada diretamente; seus artigos aparecem por meio do DOAJ e da LA Referencia. Trabalhos que não estão nessas bases não são encontrados.

**Lista de revistas.** A lista vem do DOAJ e herda sua cobertura: revistas diamante que não estão lá ficam de fora. A indicação compara vocabulário, e textos ensaísticos ou interdisciplinares tendem a ficar longe de todas as revistas.

**Dependência do modelo de linguagem.** Quando se usa IA, a qualidade da revisão depende do provedor escolhido. Esperamos que as regras de ancoragem e fundamentação reduzam erros de interpretação, mas esse efeito ainda não foi medido. Por decisão de projeto, a palavra final é do autor.

**Conferência automática.** As regras sem IA comparam o texto consigo mesmo. Elas não avaliam o argumento, não percebem uma contradição de sentido e podem apontar o que está certo.

**Privacidade com provedores na nuvem.** Com um provedor na nuvem ou com o serviço público de correção gramatical, o texto da seção é enviado para fora do computador do autor. Os modos local e sem IA evitam esse envio, mas exigem hardware ou mais trabalho manual.

**Distribuição.** Os instaladores ainda não têm assinatura digital, o que gera avisos do sistema operacional. A interface e os formatos ainda podem mudar.

Os trabalhos futuros respondem a essas limitações: avaliar a ferramenta com usuários; integrar outras fontes abertas, incluindo a Redalyc e servidores de preprints; melhorar a lista de revistas em colaboração com seus editores; e oferecer a busca aberta como serviço para outras ferramentas, o que o servidor latam-oa-mcp já permite tecnicamente.

# 9 Considerações finais

O Brasil cumpre bem uma das tarefas mais difíceis: formar mestres e doutores em escala. O problema está no que ocorre depois. Parte da pesquisa produzida por essa força de trabalho circula por modelos de publicação que cobram assinaturas ou APCs. A métrica de citações por artigo não rompe esse ciclo, porque os artigos herdam nas citações o prestígio da revista [@lariviere2010].

O LeapSpace, celebrado pela própria agência que financia a formação dos pesquisadores, tornou esse ciclo mais visível. A CANETA é uma resposta prática: uma ferramenta de apoio à escrita científica aberta, que funciona no computador do autor, se apoia em fontes abertas e registra cada uso de IA. Ela não substitui mudanças de política, mas pode torná-las mais fáceis de defender, ao mostrar que a alternativa é tecnicamente possível. Falta avaliar se ela atende às necessidades dos pesquisadores e das instituições.

Com base nesse argumento, propomos quatro frentes:

1. **Avaliar pelo conteúdo**, de acordo com os princípios da DORA [@dora2012] e do Manifesto de Leiden [@hicks2015].
2. **Investir em infraestrutura própria**, como SciELO, revistas diamante e ferramentas abertas, a exemplo da CANETA.
3. **Proteger os direitos dos autores**, por meio da retenção de direitos e de licenças abertas para pesquisas financiadas com recursos públicos.
4. **Negociar a partir da força**, como fizeram França, Alemanha, Califórnia e MIT [@fraser2023; @kwon2018; @mit2020; @uc2019].

A CANETA é software livre, e seu manifesto é um convite: usar, copiar, traduzir, criticar e melhorar. Tornar público todo o ciclo da pesquisa, do financiamento ao acesso aos resultados e às ferramentas de escrita, depende de mudanças em políticas, infraestrutura e recursos. Esta é uma contribuição para que elas pareçam possíveis.

# Contribuição de autoria

Contribuições descritas segundo a taxonomia CRediT (Contributor Roles Taxonomy).

Lucas Gouveia Omena Lopes: conceituação, análise formal, software, escrita (rascunho original).

Luana Marina de Castro Mendonça: validação, escrita (revisão e edição).

# Financiamento

Este trabalho não recebeu financiamento.

# Conflito de interesses

Lucas Gouveia Omena Lopes é o desenvolvedor da CANETA, o software descrito e comparado neste artigo. A CANETA é software livre, distribuído gratuitamente sob a licença AGPL-3.0. Os autores declaram não haver outros conflitos de interesses, financeiros ou não financeiros, relacionados a este trabalho.

# Anexo: a CANETA aplicada a este artigo {.unnumbered}

Este artigo foi revisado e editado com a própria ferramenta que descreve, nas versões 0.1.5 e 0.1.6 da CANETA, em duas sessões de trabalho realizadas em 27 e 28 de outubro de 2026. As seções A.1 a A.7 declaram o que a ferramenta fez nessas sessões e o que permaneceu sob a decisão do autor. Os números provêm do registro de eventos do projeto (log.jsonl), mantido automaticamente pela CANETA. A seção A.8 trata da revisão posterior, de dezembro de 2026. Algumas funções mudaram desde outubro; a Seção 5 descreve a versão 0.1.12.

## A.1 Ponto de partida

A versão inicial do manuscrito foi escrita em LaTeX, distribuída em vários arquivos e acompanhada de um .bib com 33 referências. O manuscrito foi importado para a CANETA como um único arquivo .zip. A ferramenta identificou o arquivo principal, dividiu o texto em 10 seções e extraiu do próprio documento o título e o resumo. Os anexos não entram nessa contagem. Os comandos de citação e o arquivo .bib foram convertidos na lista de referências do projeto.

## A.2 Revisão seção por seção

Cada uma das 10 seções passou por uma rodada independente de revisão, com os papéis de editor, especialista em referências e revisor adversário (opcional e mais exigente), além das regras automáticas de fundamentação. Para ser mantido, cada apontamento precisava citar literalmente um trecho da seção; a ferramenta descartou os que não atendiam a esse requisito. Ao todo, foram registrados 93 grupos de apontamentos:

| Seção | Apontamentos |
|:------------------------------------------------------------|------------:|
| Resumo | 10 |
| Introdução | 10 |
| Pano de fundo: formar bem, pagar três vezes | 10 |
| A métrica que captura | 9 |
| LeapSpace: a gota d'água | 8 |
| A CANETA | 11 |
| CANETA e LeapSpace | 8 |
| SciELO e acesso aberto diamante como infraestrutura soberana | 10 |
| Limitações e trabalhos futuros | 8 |
| Considerações finais | 9 |
| Total | 93 |

Na síntese qualitativa do autor, os apontamentos se concentraram em evidências insuficientes, exageros e imprecisões. Muitos pediam que as afirmações fossem delimitadas, que interpretações fossem separadas de fatos documentados e que fossem citadas fontes.

## A.3 Decisões do autor

O autor decidiu o que fazer com cada um dos 93 apontamentos. A tabela conta as decisões registradas:

| Decisão | Quantidade |
|:------------------------------------------------------------|------------:|
| Corrigido com IA (proposta revisada como diff e aceita pelo autor) | 67 |
| Corrigido com texto do próprio autor | 12 |
| Aceito, com correção feita pelo autor no editor | 8 |
| Marcado como já resolvido | 3 |
| Rejeitado, com motivo registrado | 4 |

O registro anota cada decisão no momento em que ela é tomada, inclusive quando um apontamento é decidido de novo. Por isso, a soma da tabela (94) pode passar do número de apontamentos.

Os quatro apontamentos rejeitados tratavam de questões que o autor considerou suficientemente documentadas ou implícitas no texto. Os motivos estão registrados no projeto.

## A.4 Uso de inteligência artificial

Todas as chamadas de IA feitas pela CANETA nas duas sessões utilizaram um único provedor e modelo: Codex CLI, modelo gpt-6-luna. A ferramenta registrou 134 chamadas, todas concluídas:

| Finalidade | Chamadas | Propostas aceitas |
|:--------------------------------------------------|------------:|------------:|
| Revisão das seções (papéis de revisor) | 30 | — |
| Edições pontuais, incluindo correções de apontamentos | 89 | 68 |
| Formatação e polimento de seções | 12 | 12 |
| Inserção de citações a partir das referências do projeto | 3 | 2 |

Nessas sessões, toda alteração proposta pela IA foi apresentada como diff antes de ser incorporada ao texto, e nenhuma foi aplicada sem aceite explícito. Em parte dos pedidos de correção, a IA se recusou a reescrever o trecho por entender que isso exigiria dados ou referências ausentes. Nesses casos, a correção coube ao autor. Para cada chamada, o registro armazena o provedor, o modelo e o hash do texto enviado.

## A.5 Referências

As 33 referências foram importadas do arquivo .bib original, sem resumos. Antes da inserção de citações, a CANETA buscou, em fontes abertas, informações de base para cada uma:

- 14 receberam o resumo por meio do DOI, via OpenAlex;
- 8 receberam o conteúdo da própria página, como notícias, comunicados e relatórios;
- 11 permaneceram apenas com o título. A busca por texto completo em acesso aberto, tentada para 3 delas, não encontrou cópias disponíveis.

Nenhum dado bibliográfico dessa lista foi gerado por IA: autores, títulos, datas e DOIs eram os do arquivo .bib original. As referências seguem o estilo APA, aplicado automaticamente.

## A.6 O que a CANETA não fez

Nessas sessões, a ferramenta não acrescentou referências nem produziu dados ou números. As revisões automáticas preparam o manuscrito e não substituem a avaliação por pares. Todas as decisões, inclusive a aprovação de cada seção, foram tomadas pelo autor, que responde integralmente pelo conteúdo.

## A.7 Transparência e reprodutibilidade

O registro completo do projeto, que inclui seções, histórico de versões, rodadas de revisão, decisões e chamadas de IA, pode ser exportado em um único arquivo .caneta. O código da CANETA está em <https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM> [@caneta2026].

## A.8 Revisão de dezembro de 2026

Depois das sessões descritas acima, em dezembro de 2026, o texto passou por outra revisão, feita a pedido do primeiro autor com um assistente de IA externo à CANETA. Essa revisão corrigiu erros, reescreveu trechos, atualizou a descrição do programa, escreveu o Abstract a partir do Resumo, corrigiu a autoria de uma referência e acrescentou duas [@uc2021; @deal2023]. Ela não aparece no registro da CANETA, e suas alterações não passaram pelo aceite uma a uma descrito em A.4. A lista das mudanças acompanha o manuscrito no repositório, para que os autores a confiram antes da versão final.

# Referências
