# CANETA

**C.A.N.E.T.A. — Central de Assistência e Navegação para Escrita de Textos Avançados**
*(es: Central de Asistencia y Navegación para Escritura de Textos Avanzados)*

Assistente **aberto** de escrita científica que trabalha **uma seção por vez**, com citações vindas de fontes abertas e foco em revistas **Diamond Open Access** da América Latina: gratuitas para ler **e** para publicar. É uma resposta pública a ferramentas proprietárias como o Elsevier LeapSpace, que cobram de volta pelo acesso ao conhecimento que a própria universidade produziu e revisou. Leia o [MANIFESTO](MANIFESTO.md).

[![CI](https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/actions/workflows/ci.yml/badge.svg)](https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/actions/workflows/ci.yml)
![versão](https://img.shields.io/badge/vers%C3%A3o-0.1.11-123c3a)
![licença](https://img.shields.io/badge/licen%C3%A7a-AGPL--3.0-f2c14e)

[Português](#português) · [Español](#español) · [English](#english) · [Code signing policy](CODE_SIGNING.md)

> **Estado:** versão 0.1 (alfa). Funciona de ponta a ponta, mas a interface e os formatos ainda podem mudar. Relatos de problemas são muito bem-vindos em [Issues](https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/issues).

---

## Português

### Instalação

Todos os instaladores baixam a CANETA **deste repositório**. Instalam também o [uv](https://docs.astral.sh/uv/), que traz o próprio Python, e criam o comando `caneta`. **Não é preciso** instalar Python, Node nem pandoc. Leva de 1 a 3 minutos e precisa de internet.

**Windows: o jeito mais fácil**

1. Baixe o **`CANETA-Instalador-Windows.exe`** na página de [Releases](https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/releases/latest).
2. Dê dois cliques e depois clique em **Instalar e abrir**.
3. O instalador ainda não tem assinatura digital paga. Se o Windows avisar que "protegeu o computador", clique em **Mais informações → Executar assim mesmo**.
4. Para conferir o arquivo baixado (SHA256 e atestação do build) e ver o que o instalador muda no sistema e o que a CANETA envia pela rede, leia a [política de assinatura de código (Code signing policy)](CODE_SIGNING.md).

**Windows (PowerShell)**

```powershell
irm https://raw.githubusercontent.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/main/install.ps1 | iex
```

**macOS / Linux**

```bash
curl -LsSf https://raw.githubusercontent.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/main/install.sh | sh
```

Os Releases também trazem `.zip` com `install.bat` (Windows), `Instalar CANETA.command` (macOS) e `install.sh` (Linux), para quem prefere clicar.

**Depois de instalar**
- A CANETA abre no navegador. Para abrir de novo, use **Menu Iniciar → CANETA** no Windows ou o comando `caneta`.
- A janela do servidor precisa ficar aberta enquanto você escreve. Feche-a para encerrar.
- Tudo roda **só no seu computador** (`127.0.0.1`). Os manuscritos ficam em `Documentos/CANETA`.

**Atualizar de uma versão anterior.** Salve o texto, feche a CANETA e rode o instalador da versão nova. Os projetos continuam em `Documentos/CANETA` e abrem como estavam. Veja [o que mudou na 0.1.12](docs/lancamentos/v0.1.12.md).

**Opções do instalador por linha de comando**

| Variável | Efeito |
|---|---|
| `CANETA_SEMANTIC=1` | Inclui a **busca por significado** (+≈550 MB, download único), que põe os resultados da busca de artigos em ordem de semelhança com o seu texto, mesmo em outro idioma. No `.exe`, é uma caixa de seleção. Se ela já estava ativa, as atualizações a mantêm. Também pode ser ativada depois, em Configurações. |
| `CANETA_OCR=1` | Inclui OCR para PDFs **digitalizados** (+≈80 MB). PDFs digitais comuns não precisam dele. No `.exe`, é uma caixa de seleção. |
| `CANETA_REF=main` | Instala outra tag ou branch. O padrão é a versão do instalador (`v0.1.11`). |

**Desinstalar**

```bash
uv tool uninstall caneta
```

### O que a CANETA faz

- **O artigo inteiro em uma tela.** Escolha o arquivo e veja a Visão geral: os pontos mais sérios primeiro, cada um com o trecho e um link para o lugar no texto, três revistas gratuitas, o que falta para enviar e o que não foi conferido. Sem configurar nada e sem IA. A primeira tela traz um exemplo inventado, com erros de propósito, para ver antes como funciona.
- **Folha para imprimir.** Os pontos em aberto, o que falta para enviar, o que não foi conferido, se houve IA na CANETA e o que saiu do computador, para mostrar a quem orienta ou assina o artigo com você. Não é um selo de pronto.
- **Word sem estilos de título.** Se os títulos das seções estão só em negrito ou em maiúsculas, a importação os reconhece pelo nome e avisa para você conferir.
- **Dois começos.**
  - **Importar um artigo pronto:** `.docx`, `.odt`, `.md`, `.tex` ou o **`.zip` de um projeto LaTeX**, com vários arquivos `\input`/`\include` e `.bib`. O texto é dividido em seções. Use o arquivo original: um Word convertido de PDF também abre, sem os cabeçalhos repetidos das páginas, mas a conversão costuma perder links e estragar tabelas, e a CANETA avisa. Título, autores e resumo são lidos do próprio documento, e as referências do `.bib` são importadas.
  - **Começar do zero:** você escreve uma tela por vez, com a ajuda do seu material (resultados, artigos e notas em `.zip`; PDFs são convertidos automaticamente).
- **Revisão seção por seção.**
  - Revisores independentes (editor, metodólogo, referências e, se você quiser, um adversário) apontam problemas **citando o trecho exato** e fazem uma pergunta sobre cada um. Apontamentos sem trecho literal são descartados.
  - Você responde no texto, rejeita (com motivo) ou adia cada um. Se quiser, um leitor percorre a seção frase a frase e pergunta o que faltou para entender.
- **Quem escreve é você.** Por padrão, a IA não propõe texto. No **modo assistido**, desligado por padrão em Configurações, ela também pode reescrever trechos a seu pedido. A mudança chega como **diff**, e as frases que você aceitar ficam destacadas até você reescrevê-las.
- **Citações abertas e verificáveis.**
  - Na **introdução**, a CANETA busca literatura Diamond Open Access na **SciELO**, no **DOAJ** e na **LA Referencia** e mostra, para cada frase sua, o trecho da fonte que a apoia ou contraria.
  - Nos **resultados e na discussão**, ela baixa o **texto completo** de trabalhos relacionados e põe os seus resultados ao lado dos publicados.
  - O programa só mostra um trecho depois de encontrá-lo na fonte. Se ele apoia ou não a frase é a leitura da IA, e a citação é escolha sua.
  - A IA **nunca** gera dados bibliográficos. Citações inventadas são removidas automaticamente.
- **Escolha da revista.**
  - A CANETA sugere as revistas gratuitas mais próximas do seu texto e diz por quê. Quando nenhuma é próxima, ela diz isso.
  - Cada revista mostra a prova de que é gratuita: conferida no DOAJ, com a data, dita só pela própria revista ou não confirmada. O Qualis aparece ao lado e não muda a ordem.
  - Em 118 revistas, o template é baixado do site da própria revista.
  - A mesma indicação funciona numa página web, sem instalar nada e sem o texto sair do navegador. Veja [como a indicação funciona](docs/indicacao-de-revistas.md).
- **Exportação.**
  - **Word:** usa o template da revista. Equações LaTeX viram equações nativas do Word, numeradas.
  - **LaTeX (`.zip`):** usa o template LaTeX da revista quando ela tem um, com `references.bib` e `\citep`/`\citet`.
  - Também exporta Markdown, PDF (se houver TeX instalado), BibTeX e CSL-JSON.
  - Os estilos APA, ABNT e Vancouver são aplicados automaticamente.
- **Autores e afiliações.** Nomes, afiliações, e-mail de correspondência e ORCID, recolhidos do LaTeX original ou do ORCID, entram no Word, no PDF e no LaTeX. Para revistas **duplo-cego**, o manuscrito sai anônimo, a CANETA gera uma folha de rosto separada e avisa onde o texto ainda identifica os autores.
- **Conferência sem IA.** O programa compara cada seção com o resto do manuscrito e avisa: citação que não está na lista de referências (também quando as duas foram digitadas no Word) e referência nunca citada; número do resumo que não aparece no corpo; soma de tabela que não fecha; tabela ou figura que não existe; palavra ou parágrafo repetido; frase cortada; sigla sem explicação; versão que muda ao longo do texto. Ele não corrige nada e não julga o argumento.
- **Preparação para submeter.** Uma lista do que falta, contada ou conferida pelo programa, sem IA: limites do resumo e do texto, idiomas, palavras-chave, citações e referências incompletas, anonimato, financiamento e conflito de interesses. Você cola as normas da revista e a CANETA lê os limites. A **declaração de uso de IA** é montada a partir do registro do projeto, e você edita.
- **Checkpoint.** Salve e retome o projeto inteiro num único arquivo `.caneta`, em qualquer computador.
- **Transparência.** Cada chamada de IA (provedor, modelo e hash do texto enviado) fica registrada no projeto.

### Escolha da IA, na instalação ou quando quiser

| Modo | Opções | Modelo recomendado |
|---|---|---|
| **Pago** | Claude CLI, Codex CLI (se você já usa), chave da API Anthropic, chave da API OpenAI | `claude-haiku-5-5`, `gpt-6-luna` |
| **Gratuito no seu computador** (recomendado) | Ollama, se você tiver hardware. Nada sai da sua máquina | o que você instalar |
| **Gratuito na nuvem, para testar** | Codex CLI com conta gratuita do ChatGPT; NVIDIA NIM, com a chave de teste de [build.nvidia.com](https://build.nvidia.com) (botão **Testar modelos** para os Nemotron) | `gpt-6-luna`, `nvidia/nemotron-3.5-lightning-30b-a3b` |
| **Sem IA** | A escrita é sua; a CANETA busca citações, sugere revistas, verifica a fundamentação e corrige a gramática (LanguageTool) | — |

A própria CANETA busca as fontes e as coloca no texto enviado ao modelo. Por isso **qualquer provedor** funciona do mesmo jeito, e sabemos exatamente o que o modelo viu.

**Privacidade:** com provedores na nuvem e o LanguageTool público, o texto da seção sai da sua máquina. Para trabalhos sensíveis, use o Ollama ou o modo sem IA. A chave gratuita da NVIDIA é só para teste: os [termos](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) proíbem enviar informação confidencial, e um artigo não publicado costuma ser.

### O artigo sobre a CANETA

*CANETA: uma alternativa aberta e soberana para a escrita científica latino-americana diante do LeapSpace*, de Lucas Gouveia Omena Lopes e Luana Marina de Castro Mendonça. **Preprint em revisão**, em português, com resumo em inglês: [PDF](docs/artigo/artigo.pdf) · [texto editável](docs/artigo/artigo.md) · [o que mudou](docs/artigo/mudancas.md).

### Estrutura do repositório

```
src/caneta/              aplicativo (FastAPI + htmx, roda localmente)
packages/latam-oa-mcp/   servidor MCP de busca em fontes abertas (SciELO, DOAJ, LA Referencia, Oasisbr)
install.ps1, install.sh  instaladores de um comando (baixam deste repositório)
packaging/               instalador gráfico do Windows (.exe) e lançadores .bat/.command
scripts/                 geração do release, da lista de revistas e da página web
web/                     página web da indicação de revistas (estática, sem servidor)
tests/                   testes (pytest)
docs/artigo/             o artigo sobre a CANETA
```

O [`latam-oa-mcp`](packages/latam-oa-mcp) também funciona sozinho, como servidor MCP para Claude Code, Codex ou outro agente.

### Para desenvolver

```bash
git clone https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM && cd CANETA_LATAM
uv sync
uv run caneta
uv run pytest
uv run ruff check src tests scripts packaging
```

Para gerar os instaladores (o `.exe` só pode ser gerado no Windows), use o comando abaixo. Antes de compartilhar, publique a tag `v<versão>`, porque é dela que os instaladores baixam.

```bash
uv run python scripts/build_release.py
```

Os instaladores usam as versões das bibliotecas com que os testes rodam. Depois de mudar o `uv.lock`, atualize a lista delas (um teste avisa se você esquecer):

```bash
uv run python scripts/tested_versions.py
```

Veja [CONTRIBUTING.md](CONTRIBUTING.md). Para citar a CANETA, use o [CITATION.cff](CITATION.cff).

### Licenças

- **Código:** [AGPL-3.0](LICENSE). Quem oferecer a CANETA como serviço precisa abrir suas modificações.
- **Textos** (manifesto, documentação): [CC BY 4.0](LICENSE-docs).
- **Estilos CSL:** CC BY-SA 3.0.
- **Dados de revistas:** metadados do [DOAJ](https://doaj.org), CC0 1.0. Veja [`src/caneta/data/journals`](src/caneta/data/journals/README.md).
- **Bibliotecas web incluídas:** licenças em [`src/caneta/web/static/vendor/LICENSES.md`](src/caneta/web/static/vendor/LICENSES.md).
- Os **templates das revistas não são redistribuídos.** São baixados do site de cada revista quando você a escolhe.

---

## Español

CANETA es un asistente **abierto** de escritura científica, **sección por sección**, enfocado en revistas de **Acceso Abierto Diamante** de América Latina.

- Importa un artículo (`.docx`, `.odt`, `.md`, `.tex` o el `.zip` de un proyecto LaTeX) o empieza desde cero.
- Cada sección se revisa de forma independiente. Los revisores citan el fragmento exacto y tú decides cada observación.
- Las citas vienen de **SciELO**, **DOAJ** y **LA Referencia**; la IA nunca las inventa.
- Sugiere las revistas gratuitas más cercanas a tu texto, con la fecha en que DOAJ confirmó la gratuidad, y exporta a Word o LaTeX.
- La IA es opcional: local y gratuita (Ollama), de pago (Claude, Codex), gratuita para probar (Codex gratuito, NVIDIA NIM, nunca con texto confidencial) o **sin IA**.

**Instalación:**
- **Windows:** descarga `CANETA-Instalador-Windows.exe` en [Releases](https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/releases/latest), o ejecuta `irm https://raw.githubusercontent.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/main/install.ps1 | iex`.
- **macOS y Linux:** `curl -LsSf https://raw.githubusercontent.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/main/install.sh | sh`.
- Luego ejecuta `caneta`.

**El artículo sobre CANETA** (preprint en revisión, en portugués, con resumen en inglés): [PDF](docs/artigo/artigo.pdf).

## English

CANETA is an **open** scientific writing assistant that works **one section at a time**, focused on Latin American **Diamond Open Access** journals.

- Import a paper (`.docx`, `.odt`, `.md`, `.tex` or a LaTeX project `.zip`) or start from scratch.
- Each section is reviewed independently. Reviewers quote the exact passage and you decide each finding.
- Citations come from **SciELO**, **DOAJ** and **LA Referencia** and are never invented by the AI.
- It suggests the free journals closest to your text, with the date DOAJ confirmed they charge nothing, and exports to Word or LaTeX.
- AI is optional: local and free (Ollama), paid (Claude, Codex), free for trying out (free Codex, NVIDIA NIM, never with confidential text) or **no AI**.

**Install:**
- **Windows:** download `CANETA-Instalador-Windows.exe` from [Releases](https://github.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/releases/latest) (see the [Code signing policy](CODE_SIGNING.md) for verification, privacy and uninstalling), or run `irm https://raw.githubusercontent.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/main/install.ps1 | iex`.
- **macOS and Linux:** `curl -LsSf https://raw.githubusercontent.com/Ciencia-de-Mundo-Aberto/CANETA_LATAM/main/install.sh | sh`.
- Then run `caneta`.

**The paper on CANETA** (preprint under revision, in Portuguese, with an English abstract): [PDF](docs/artigo/artigo.pdf).
