"""
Confere o Formulário Google da lista:
  1. Lê a página do formulário e mostra o entry.NÚMERO de cada pergunta.
  2. Com --enviar-teste, manda uma resposta de teste com código "TESTE"
     (código inválido, nunca entra na base) e mostra se ela apareceu na planilha.

Uso:
  python ferramentas/testar_formulario.py URL_DO_FORMULARIO [--enviar-teste]
"""

import argparse
import csv
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

UA = "ListaDeCompras-teste/1.0"


def baixar(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


def perguntas(html: str):
    m = re.search(r"FB_PUBLIC_LOAD_DATA_\s*=\s*(\[.*?\]);\s*</script>", html, re.S)
    if not m:
        sys.exit("Não achei os dados do formulário na página.")
    dados = json.loads(m.group(1))
    saida = []
    for item in dados[1][1] or []:
        titulo = item[1]
        if len(item) > 4 and item[4]:
            saida.append((titulo, item[4][0][0]))
    return saida


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--enviar-teste", action="store_true")
    args = ap.parse_args()

    base = args.url.split("/viewform")[0]
    lista = perguntas(baixar(base + "/viewform"))
    for titulo, eid in lista:
        print(f"PERGUNTA: {titulo} -> entry.{eid}")
    print(f"FORM_URL: {base}/formResponse")

    if args.enviar_teste:
        ids = {t.strip().lower(): e for t, e in lista}
        cod = ids.get("código") or ids.get("codigo")
        nome = ids.get("nome")
        if not (cod and nome):
            sys.exit("Perguntas Código e Nome não encontradas.")
        corpo = urllib.parse.urlencode({f"entry.{cod}": "TESTE", f"entry.{nome}": "Teste do app (pode apagar)"}).encode()
        req = urllib.request.Request(base + "/formResponse", data=corpo, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            print(f"ENVIO: HTTP {r.status}")
        cfg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "formulario.json")
        csv_url = json.load(open(cfg, encoding="utf-8")).get("csv")
        for tentativa in range(12):
            time.sleep(30)
            linhas = list(csv.reader(io.StringIO(baixar(csv_url))))
            achou = any("TESTE" in l for l in linhas[1:])
            print(f"PLANILHA: {len(linhas) - 1} respostas, teste {'apareceu' if achou else 'ainda não apareceu'}")
            if achou:
                break


if __name__ == "__main__":
    main()
