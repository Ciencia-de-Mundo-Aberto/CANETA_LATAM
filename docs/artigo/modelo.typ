#set document(title: "CANETA: uma alternativa aberta e soberana para a escrita científica latino-americana diante do LeapSpace", author: ("Lucas Gouveia Omena Lopes", "Luana Marina de Castro Mendonça"))
#set page(paper: "a4", margin: (x: 2.4cm, y: 2.4cm), footer: context [
  #set text(size: 8.5pt, fill: luma(90))
  Preprint em revisão. Versão de 30 de dezembro de 2026. #h(1fr) #counter(page).display()
])
#set text(font: ("Libertinus Serif",), size: 11pt, lang: "pt", region: "BR", hyphenate: true)
#set par(justify: true, leading: 0.68em, spacing: 1.05em)
#set list(indent: 0.6em)
#set enum(indent: 0.6em)
#show heading: set block(above: 1.5em, below: 0.8em)
#show heading.where(level: 1): set text(size: 14pt)
#show heading.where(level: 2): set text(size: 12pt)
#show link: set text(fill: rgb("#12555a"))
#show figure.caption: it => block(width: 100%, align(left, text(size: 9.5pt, it.body)))
#show figure.where(kind: table): set block(breakable: true)
#show table: set text(size: 9.5pt)
#show table: set par(justify: false)
#show table.cell.where(y: 0): set text(weight: "bold")
#show table.cell: set align(left)
#set table(inset: 5pt, stroke: (x, y) => (bottom: 0.4pt + luma(170)))

#align(center)[
  #text(size: 17pt, weight: "bold")[#par(justify: false)[CANETA: uma alternativa aberta e soberana para a escrita científica latino-americana diante do LeapSpace]]
  #v(0.6em)
  Lucas Gouveia Omena Lopes, ORCID #link("https://orcid.org/0000-0001-7761-7293")[0000-0001-7761-7293] \
  Luana Marina de Castro Mendonça, ORCID #link("https://orcid.org/0000-0002-0302-4046")[0000-0002-0302-4046] \
  Universidade Federal de Alagoas (UFAL)
]
#v(0.8em)

$if(highlighting-definitions)$
$highlighting-definitions$
$endif$
$body$
