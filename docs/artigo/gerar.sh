#!/bin/sh
# Gera artigo.pdf a partir de artigo.md. Precisa do pandoc e do typst (https://typst.app).
set -e
cd "$(dirname "$0")"
pandoc artigo.md --citeproc --csl ../../src/caneta/data/csl/apa.csl --template modelo.typ -t typst-citations -o artigo.typ
# "22(82)" em itálico: sem o ponto e vírgula, o typst lê o parêntese como chamada de função
sed -i.bak -E 's/(#emph\[[^]]*\])\(/\1;(/g' artigo.typ
typst compile artigo.typ artigo.pdf
rm artigo.typ artigo.typ.bak
