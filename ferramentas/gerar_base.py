"""
Gera a base de produtos da Lista de compras (pasta base/).

O que faz:
  1. Baixa as exportações diárias da Open Food Facts, Open Beauty Facts e
     Open Products Facts (arquivos .csv.gz, separados por tab) e lê linha por
     linha, sem descompactar tudo no disco.
  2. Fica só com produtos vendidos no Brasil (país "en:brazil") ou com código
     brasileiro (começa com 789 ou 790).
  3. Monta um nome curto: nome do produto + marca + tamanho.
  4. Se houver ferramentas/formulario.json (ou a variável FORMULARIO_CSV), lê as
     respostas do Formulário Google (planilha publicada como CSV). Código sem nome na
     base recebe o primeiro envio. Código que já tem nome só troca quando "votos"
     envios (padrão 2) mandam o mesmo nome, sem contar maiúsculas, acentos e espaços.
     Nomes com link, e-mail ou marcação são ignorados. Envios com assinatura válida
     da senha de dono (segredo CHAVE_DONO do GitHub) valem sobre todos os outros.
  5. Junta os arquivos da pasta contribuicoes/ (produtos confirmados à mão,
     como os exportados pela versão do Claude). Eles substituem o nome da base.
  6. Se a variável SERVICO_URL estiver definida, busca as correções aprovadas
     no seu serviço de nomes (/correcoes.json) e elas substituem o nome da base.
  7. Grava base/00.json ... base/99.json (separado pelos 2 últimos dígitos do
     código, para o app baixar só um pedaço pequeno) e base/info.json.

Uso:
  python ferramentas/gerar_base.py
  python ferramentas/gerar_base.py --arquivo meu_teste.csv.gz   (testar com arquivo local)

Licença dos dados: Open Database License (ODbL). A base gerada também é ODbL
e precisa manter o crédito à Open Food Facts.
"""

import argparse
import csv
import gzip
import hashlib
import hmac
import io
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone

FONTES = [
    ("Open Food Facts", "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"),
    ("Open Beauty Facts", "https://static.openbeautyfacts.org/data/en.openbeautyfacts.org.products.csv.gz"),
    ("Open Products Facts", "https://static.openproductsfacts.org/data/en.openproductsfacts.org.products.csv.gz"),
]
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_BASE = os.path.join(RAIZ, "base")
PASTA_CONTRIB = os.path.join(RAIZ, "contribuicoes")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
USER_AGENT = "ListaDeCompras-base/1.0" + (f" (+https://github.com/{REPO})" if REPO else "")


def gtin_valido(codigo: str) -> bool:
    if not re.fullmatch(r"\d{8}|\d{13}|\d{14}", codigo):
        return False
    d = [int(c) for c in codigo]
    verificador = d.pop()
    soma = sum(x * (3 if i % 2 == 0 else 1) for i, x in enumerate(reversed(d)))
    return (10 - soma % 10) % 10 == verificador


def normalizar_codigo(bruto: str):
    codigo = re.sub(r"\D", "", bruto or "")
    if len(codigo) == 12:  # UPC-A vira EAN-13 com zero na frente
        codigo = "0" + codigo
    if len(codigo) == 14 and codigo.startswith("0"):
        codigo = codigo[1:]
    return codigo if gtin_valido(codigo) else None


def simplificar(texto: str) -> str:
    import unicodedata
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip()


def limpar(texto) -> str:
    texto = re.sub(r"[\x00-\x1f\x7f<>]", " ", str(texto or ""))
    return re.sub(r"\s+", " ", texto).strip()


def montar_nome(nome, marcas, quantidade) -> str:
    base = limpar(nome)
    if len(base) < 2:
        return ""
    marca = limpar(str(marcas or "").split(",")[0])
    if marca and simplificar(marca) not in simplificar(base):
        base += " " + marca
    qtd = limpar(quantidade)
    if qtd and len(qtd) <= 20 and simplificar(qtd).replace(" ", "") not in simplificar(base).replace(" ", ""):
        base += " " + qtd
    return base[:80]


def do_brasil(codigo: str, paises: str) -> bool:
    if codigo.startswith(("789", "790")):
        return True
    return "en:brazil" in (paises or "").split(",")


def abrir(origem: str):
    if origem.startswith("https://"):
        req = urllib.request.Request(origem, headers={"User-Agent": USER_AGENT})
        bruto = urllib.request.urlopen(req, timeout=120)
    else:
        bruto = open(origem, "rb")
    texto = io.TextIOWrapper(gzip.GzipFile(fileobj=bruto), encoding="utf-8", errors="replace", newline="")
    return csv.DictReader(texto, delimiter="\t", quoting=csv.QUOTE_NONE)


def ler_fonte(rotulo: str, origem: str, produtos: dict) -> int:
    csv.field_size_limit(sys.maxsize)
    novos = lidas = 0
    inicio = time.time()
    for linha in abrir(origem):
        lidas += 1
        if lidas % 500000 == 0:
            print(f"  {rotulo}: {lidas:,} linhas lidas, {novos:,} produtos do Brasil", flush=True)
        codigo = normalizar_codigo(linha.get("code"))
        if not codigo or codigo in produtos:
            continue
        if not do_brasil(codigo, linha.get("countries_tags")):
            continue
        nome = montar_nome(linha.get("product_name"), linha.get("brands"), linha.get("quantity"))
        if nome:
            produtos[codigo] = nome
            novos += 1
    print(f"{rotulo}: {lidas:,} linhas, {novos:,} produtos novos em {time.time() - inicio:.0f}s", flush=True)
    return novos


def buscar_correcoes(servico: str) -> dict:
    url = servico.rstrip("/") + "/correcoes.json"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        dados = json.loads(resp.read().decode("utf-8"))
    correcoes = {}
    for codigo, nome in (dados.get("correcoes") or {}).items():
        codigo = normalizar_codigo(codigo)
        nome = limpar(nome)[:80]
        if codigo and len(nome) >= 2:
            correcoes[codigo] = nome
    return correcoes


def ler_contribuicoes() -> dict:
    """Lê contribuicoes/*.json ({"codigo": "nome"}), em ordem alfabética de arquivo."""
    juntas = {}
    if not os.path.isdir(PASTA_CONTRIB):
        return juntas
    for nome_arquivo in sorted(os.listdir(PASTA_CONTRIB)):
        if not nome_arquivo.endswith(".json"):
            continue
        try:
            with open(os.path.join(PASTA_CONTRIB, nome_arquivo), encoding="utf-8") as f:
                dados = json.load(f)
        except Exception as erro:
            print(f"Ignorei {nome_arquivo}: {erro}", flush=True)
            continue
        for codigo, nome in (dados.items() if isinstance(dados, dict) else []):
            codigo = normalizar_codigo(str(codigo))
            nome = limpar(nome)[:80] if isinstance(nome, str) else ""
            if codigo and len(nome) >= 2:
                juntas[codigo] = nome
    return juntas


def nome_aceitavel(nome: str) -> bool:
    if not (2 <= len(nome) <= 80):
        return False
    if re.search(r"https?:|www\.|\.com|@|[<>{}\[\]]", nome, re.I):
        return False
    return bool(re.search(r"[A-Za-zÀ-ÿ]{2}", nome))


def melhor_grafia(variantes: list) -> str:
    """Entre grafias do mesmo nome, prefere a que não está toda em minúsculas nem toda em maiúsculas."""
    def nota(t):
        return (t != t.lower()) + (t != t.upper())
    return max(variantes, key=nota)  # max devolve a primeira em caso de empate


def codigo_da_planilha(bruto: str):
    """A planilha pode tirar zeros à esquerda (guarda o código como número): tenta de volta."""
    digitos = re.sub(r"\D", "", bruto or "")
    codigo = normalizar_codigo(digitos)
    if codigo or not digitos:
        return codigo
    for tamanho in (8, 13):
        if len(digitos) < tamanho:
            codigo = normalizar_codigo(digitos.zfill(tamanho))
            if codigo:
                return codigo
    return None


def assinatura_ok(chave: str, codigo: str, nome: str, assinatura: str) -> bool:
    if not (chave and assinatura):
        return False
    esperado = hmac.new(chave.encode("utf-8"), f"{codigo}|{nome}".encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, assinatura.strip().lower())


def ler_formulario(url: str, chave_dono: str = "") -> tuple:
    """Respostas do formulário.
    Devolve (envios, dono): envios = {codigo: {chave_normalizada: [grafias...]}} na ordem do primeiro
    envio; dono = {codigo: nome} dos envios com assinatura válida da senha de dono (o mais novo vale)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        texto = resp.read().decode("utf-8-sig", errors="replace")
    linhas = list(csv.reader(io.StringIO(texto)))
    if not linhas:
        return {}
    cab = [simplificar(c) for c in linhas[0]]
    col_cod = next((i for i, c in enumerate(cab) if "codigo" in c), None)
    col_nome = next((i for i, c in enumerate(cab) if c.startswith("nome") or c == "nome do produto"), None)
    if col_cod is None or col_nome is None:
        raise ValueError(f"colunas Código e Nome não encontradas no cabeçalho: {linhas[0]}")
    col_ass = next((i for i, c in enumerate(cab) if c.startswith("assinatura")), None)
    envios, dono = {}, {}
    validos = 0
    for linha in linhas[1:]:
        if len(linha) <= max(col_cod, col_nome):
            continue
        codigo = codigo_da_planilha(linha[col_cod])  # "TESTE" e códigos inválidos viram None
        if not codigo or (len(codigo) == 13 and codigo.startswith("2")):
            continue
        if col_ass is not None and len(linha) > col_ass and chave_dono:
            enviado = re.sub(r"\s+", " ", linha[col_nome]).strip()[:80]
            if assinatura_ok(chave_dono, codigo, enviado, linha[col_ass]):
                nome_dono = limpar(enviado)[:80]
                if len(nome_dono) >= 2:
                    dono[codigo] = nome_dono
                    continue
        nome = limpar(linha[col_nome])[:80]
        if not nome_aceitavel(nome):
            continue
        validos += 1
        grupos = envios.setdefault(codigo, {})
        grupos.setdefault(simplificar(nome), []).append(nome)
    print(f"Formulário: {len(linhas) - 1} respostas, {validos} válidas, {len(envios)} códigos, {len(dono)} do dono", flush=True)
    return envios, dono


def aplicar_formulario(produtos: dict, envios: dict, votos_minimos: int) -> tuple:
    """Regra combinada com o Hugo em 29/12:
    - código sem nome na base: entra o primeiro envio válido (ou o mais votado, se algum tiver votos);
    - código que já tem nome: só troca quando votos_minimos envios mandam o mesmo nome
      (comparando sem maiúsculas, acentos e espaços extras).
    Devolve (novos, trocados)."""
    novos = trocados = 0
    for codigo, grupos in envios.items():
        mais_votado = max(grupos.items(), key=lambda kv: len(kv[1]))  # empate: o primeiro enviado
        chave, grafias = mais_votado
        atual = produtos.get(codigo)
        if not atual:
            produtos[codigo] = melhor_grafia(grafias)
            novos += 1
        elif len(grafias) >= votos_minimos and simplificar(atual) != chave:
            produtos[codigo] = melhor_grafia(grafias)
            trocados += 1
    return novos, trocados


def gravar(produtos: dict, fontes_usadas: list, correcoes: int, contribuicoes: int = 0, formulario: int = 0,
           origem: dict = None):
    os.makedirs(PASTA_BASE, exist_ok=True)
    # De onde veio cada nome (só o app no modo dono lê): f = formulário, c = contribuicoes/,
    # d = assinado pelo dono, s = serviço. Código que não aparece aqui veio da Open Food Facts e irmãos.
    pasta_origem = os.path.join(PASTA_BASE, "origem")
    os.makedirs(pasta_origem, exist_ok=True)
    origens = {f"{i:02d}": {} for i in range(100)}
    for codigo, letra in (origem or {}).items():
        if codigo in produtos:
            origens[codigo[-2:]][codigo] = letra
    for nome, conteudo in origens.items():
        with open(os.path.join(pasta_origem, nome + ".json"), "w", encoding="utf-8") as f:
            json.dump(conteudo, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    partes = {f"{i:02d}": {} for i in range(100)}
    for codigo in sorted(produtos):
        partes[codigo[-2:]][codigo] = produtos[codigo]
    for nome, conteudo in partes.items():
        with open(os.path.join(PASTA_BASE, nome + ".json"), "w", encoding="utf-8") as f:
            json.dump(conteudo, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    info = {
        "gerado": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "total": len(produtos),
        "formulario": formulario,
        "contribuicoes": contribuicoes,
        "correcoes": correcoes,
        "fontes": fontes_usadas,
        "licenca": "Open Database License (ODbL). Dados da Open Food Facts e projetos irmãos, mais correções de usuários.",
    }
    with open(os.path.join(PASTA_BASE, "info.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arquivo", action="append", help="arquivo .csv.gz local no lugar dos downloads (pode repetir)")
    args = ap.parse_args()

    origens = [(os.path.basename(a), a) for a in args.arquivo] if args.arquivo else FONTES
    produtos, usadas = {}, []
    for rotulo, origem in origens:
        try:
            ler_fonte(rotulo, origem, produtos)
            usadas.append(rotulo)
        except Exception as erro:
            print(f"Falhou {rotulo}: {erro}", flush=True)

    if not usadas:
        sys.exit("Nenhuma fonte foi lida. A base antiga fica como está.")
    if not args.arquivo and "Open Food Facts" not in usadas:
        sys.exit("A Open Food Facts não foi lida. A base antiga fica como está.")

    n_form = 0
    dono = {}
    origem = {}
    form_csv = os.environ.get("FORMULARIO_CSV", "").strip()
    votos_cfg = os.environ.get("VOTOS_FORMULARIO", "")
    cfg_path = os.path.join(RAIZ, "ferramentas", "formulario.json")
    if not form_csv and os.path.exists(cfg_path):
        try:
            with open(cfg_path, encoding="utf-8") as f:
                cfg = json.load(f)
            form_csv = str(cfg.get("csv") or "").strip()
            votos_cfg = votos_cfg or str(cfg.get("votos") or "")
        except Exception as erro:
            print(f"Ignorei ferramentas/formulario.json: {erro}", flush=True)
    if form_csv and not form_csv.startswith("https://docs.google.com/"):
        print("O link do formulário não é do Google Planilhas; ignorei.", flush=True)
        form_csv = ""
    if form_csv:
        try:
            votos = max(1, int(votos_cfg or 2))
            envios, dono = ler_formulario(form_csv, os.environ.get("CHAVE_DONO", "").strip())
            antes = dict(produtos)
            novos, trocados = aplicar_formulario(produtos, envios, votos)
            origem.update({c: "f" for c, n in produtos.items() if antes.get(c) != n})
            n_form = novos + trocados
            print(f"Formulário: {novos} nomes novos, {trocados} nomes trocados", flush=True)
        except Exception as erro:
            print(f"Não consegui ler o formulário: {erro}", flush=True)

    contrib = ler_contribuicoes()
    produtos.update(contrib)
    origem.update({c: "c" for c in contrib})
    print(f"Contribuições da pasta contribuicoes/: {len(contrib)}", flush=True)

    # Nomes do Hugo mandados pelo app com a senha de dono: valem sobre tudo,
    # inclusive contribuicoes/, porque são as correções mais recentes dele.
    if form_csv and dono:
        produtos.update(dono)
        origem.update({c: "d" for c in dono})
        print(f"Nomes do dono pelo formulário: {len(dono)}", flush=True)

    n_correcoes = 0
    servico = os.environ.get("SERVICO_URL", "").strip()
    if servico:
        try:
            correcoes = buscar_correcoes(servico)
            produtos.update(correcoes)
            origem.update({c: "s" for c in correcoes})
            n_correcoes = len(correcoes)
            print(f"Correções do serviço: {n_correcoes}", flush=True)
        except Exception as erro:
            print(f"Não consegui ler as correções do serviço: {erro}", flush=True)

    gravar(produtos, usadas, n_correcoes, len(contrib), n_form, origem)
    print(f"Base gravada: {len(produtos):,} produtos em {PASTA_BASE}", flush=True)


if __name__ == "__main__":
    main()
