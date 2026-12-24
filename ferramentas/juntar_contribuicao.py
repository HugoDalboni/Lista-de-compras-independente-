"""
Junta produtos exportados da versão do Claude ("Copiar produtos") num arquivo
da pasta contribuicoes/.

Uso:
  python ferramentas/juntar_contribuicao.py texto_colado.txt
  python ferramentas/juntar_contribuicao.py texto_colado.txt --arquivo contribuicoes/hugo.json

O texto começa com "PRODUTOS-LISTA-1 " seguido de um JSON {"codigo": "nome"}.
Nomes novos substituem os antigos do mesmo código. Preços não entram.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gerar_base import limpar, normalizar_codigo  # noqa: E402

PREFIXO = "PRODUTOS-LISTA-1"


def ler_exportacao(texto: str) -> dict:
    texto = texto.strip()
    if not texto.startswith(PREFIXO):
        raise ValueError("O texto não começa com PRODUTOS-LISTA-1. Copie de novo pelo botão Copiar produtos.")
    dados = json.loads(texto[len(PREFIXO):].strip())
    if not isinstance(dados, dict):
        raise ValueError("Formato inesperado.")
    produtos = {}
    for codigo, nome in dados.items():
        codigo = normalizar_codigo(str(codigo))
        nome = limpar(nome)[:80] if isinstance(nome, str) else ""
        if codigo and len(nome) >= 2 and not (len(codigo) == 13 and codigo.startswith("2")):
            produtos[codigo] = nome
    return produtos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada", help="arquivo com o texto copiado")
    ap.add_argument("--arquivo", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "contribuicoes", "hugo.json"))
    args = ap.parse_args()

    with open(args.entrada, encoding="utf-8") as f:
        novos = ler_exportacao(f.read())
    atuais = {}
    if os.path.exists(args.arquivo):
        with open(args.arquivo, encoding="utf-8") as f:
            atuais = json.load(f)
    mudou = {k: v for k, v in novos.items() if atuais.get(k) != v}
    atuais.update(novos)
    os.makedirs(os.path.dirname(args.arquivo), exist_ok=True)
    with open(args.arquivo, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(atuais.items())), f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"{len(novos)} produtos lidos, {len(mudou)} novos ou alterados, {len(atuais)} no arquivo.")


if __name__ == "__main__":
    main()
