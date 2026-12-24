"""
Serviço de nomes da Lista de compras.

Recebe um código de barras (EAN/GTIN) e devolve o nome do produto em JSON.
Ordem da busca:
  1. Cache próprio (SQLite), para não repetir consultas.
  2. Open Food Facts, Open Beauty Facts e Open Products Facts (grátis, sem chave).
  3. Cosmos da Bluesoft, só se você configurar COSMOS_TOKEN e COSMOS_URL.
     A chave fica aqui no servidor e nunca vai para o app.
  4. Nomes enviados pelas pessoas que usam o app (se PERMITIR_CONTRIBUICOES=1).
     Uma correção que VOTOS_MINIMOS pessoas diferentes mandaram igual passa na
     frente das fontes. Com menos votos, só vale quando nenhuma fonte tem nome.

Rotas:
  GET  /nome/<codigo>   -> 200 {"nome": "...", "fonte": "..."}  ou  404 {"nome": null}
  POST /nome/<codigo>   corpo {"nome": "..."}  (só com PERMITIR_CONTRIBUICOES=1)
  GET  /correcoes.json  -> correções aprovadas, para o GitHub juntar na base
  GET  /saude           -> {"ok": true}

Configuração por variáveis de ambiente (todas opcionais):
  CONTATO                 e-mail ou site para o User-Agent pedido pela Open Food Facts
  COSMOS_TOKEN            sua chave da Cosmos
  COSMOS_URL              endereço da consulta por GTIN, com {gtin} no lugar do código,
                          copiado da documentação da Cosmos depois de entrar na conta
  PERMITIR_CONTRIBUICOES  "1" para aceitar nomes enviados pelo app
  VOTOS_MINIMOS           quantas pessoas diferentes precisam mandar o mesmo nome
                          para a correção valer sobre as fontes. Padrão: 2
  ORIGENS_PERMITIDAS      sites que podem chamar o serviço, separados por vírgula
                          (ex.: https://seunome.github.io). Padrão: "*" (qualquer um)
  BANCO                   caminho do arquivo SQLite. Padrão: nomes.db ao lado deste arquivo
"""

import json
import os
import re
import sqlite3
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone

from flask import Flask, g, jsonify, request

app = Flask(__name__)

PASTA = os.path.dirname(os.path.abspath(__file__))
BANCO = os.environ.get("BANCO", os.path.join(PASTA, "nomes.db"))
CONTATO = os.environ.get("CONTATO", "sem-contato")
USER_AGENT = f"ListaDeCompras/1.0 ({CONTATO})"
COSMOS_TOKEN = os.environ.get("COSMOS_TOKEN", "")
COSMOS_URL = os.environ.get("COSMOS_URL", "")
PERMITIR_CONTRIBUICOES = os.environ.get("PERMITIR_CONTRIBUICOES") == "1"
VOTOS_MINIMOS = max(1, int(os.environ.get("VOTOS_MINIMOS", "2") or 2))
ORIGENS = [o.strip() for o in os.environ.get("ORIGENS_PERMITIDAS", "*").split(",") if o.strip()]

FONTES_ABERTAS = [
    ("world.openfoodfacts.org", "Open Food Facts"),
    ("world.openbeautyfacts.org", "Open Beauty Facts"),
    ("world.openproductsfacts.org", "Open Products Facts"),
]
DIAS_ACHADO = 90        # por quanto tempo confiar num nome guardado
DIAS_NAO_ACHADO = 7     # por quanto tempo não repetir a busca de um código sem nome
LIMITE_CONTRIB_HORA = 30  # nomes que um mesmo IP pode enviar por hora


# ---------- banco ----------

def banco():
    if "db" not in g:
        g.db = sqlite3.connect(BANCO)
        g.db.execute(
            "CREATE TABLE IF NOT EXISTS produtos ("
            " codigo TEXT PRIMARY KEY, nome TEXT, fonte TEXT, quando REAL)"
        )
        g.db.execute(
            "CREATE TABLE IF NOT EXISTS contribuicoes ("
            " codigo TEXT, nome TEXT, ip TEXT, quando REAL)"
        )
    return g.db


@app.teardown_appcontext
def fechar_banco(_erro):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# ---------- utilidades ----------

def gtin_valido(codigo: str) -> bool:
    """Confere o dígito verificador de EAN-8, UPC-A (12), EAN-13 e GTIN-14."""
    if not re.fullmatch(r"\d{8}|\d{12}|\d{13}|\d{14}", codigo):
        return False
    digitos = [int(c) for c in codigo]
    verificador = digitos.pop()
    soma = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digitos)))
    return (10 - soma % 10) % 10 == verificador


def simplificar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", str(texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip()


def limpar_nome(nome) -> str:
    nome = re.sub(r"[\x00-\x1f\x7f<>]", "", str(nome or ""))
    return re.sub(r"\s+", " ", nome).strip()[:80]


def buscar_json(url: str, cabecalhos: dict):
    """Faz um GET e devolve o JSON, None se 404, ou levanta erro."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **cabecalhos})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        if erro.code == 404:
            return None
        raise


def montar_nome_off(produto: dict) -> str:
    base = limpar_nome(
        produto.get("product_name_pt") or produto.get("product_name")
        or produto.get("generic_name_pt") or produto.get("generic_name")
    )
    if not base:
        return ""
    marca = str(produto.get("brands") or "").split(",")[0].strip()
    if marca and simplificar(marca) not in simplificar(base):
        base += " " + marca
    qtd = limpar_nome(produto.get("quantity"))
    if qtd and len(qtd) <= 20 and simplificar(qtd).replace(" ", "") not in simplificar(base).replace(" ", ""):
        base += " " + qtd
    return base[:80]


# ---------- fontes ----------

def fonte_abertas(codigo: str):
    erro_guardado = None
    campos = "product_name,product_name_pt,generic_name,generic_name_pt,brands,quantity"
    for host, rotulo in FONTES_ABERTAS:
        try:
            dados = buscar_json(f"https://{host}/api/v2/product/{codigo}.json?fields={campos}", {})
        except Exception as erro:  # rede fora, 429, 5xx
            erro_guardado = erro
            continue
        if dados and dados.get("status") == 1 and dados.get("product"):
            nome = montar_nome_off(dados["product"])
            if nome:
                return nome, rotulo
    if erro_guardado:
        raise erro_guardado
    return None


def fonte_cosmos(codigo: str):
    if not (COSMOS_TOKEN and COSMOS_URL and "{gtin}" in COSMOS_URL):
        return None
    dados = buscar_json(COSMOS_URL.replace("{gtin}", codigo), {"X-Cosmos-Token": COSMOS_TOKEN})
    # Confira na documentação da Cosmos o nome do campo com a descrição do produto.
    nome = limpar_nome((dados or {}).get("description"))
    return (nome, "Cosmos") if nome else None


def fonte_contribuicoes(codigo: str, votos_minimos: int = 1):
    """Nome mais votado para o código (votos = pessoas diferentes)."""
    if not PERMITIR_CONTRIBUICOES:
        return None
    linha = banco().execute(
        "SELECT nome, COUNT(DISTINCT ip) AS votos FROM contribuicoes WHERE codigo = ?"
        " GROUP BY lower(nome) ORDER BY votos DESC, MAX(quando) DESC LIMIT 1",
        (codigo,),
    ).fetchone()
    if linha and linha[1] >= votos_minimos:
        return linha[0], "Correção de usuários"
    return None


# ---------- rotas ----------

@app.after_request
def cors(resp):
    origem = request.headers.get("Origin", "")
    if "*" in ORIGENS:
        resp.headers["Access-Control-Allow-Origin"] = "*"
    elif origem in ORIGENS:
        resp.headers["Access-Control-Allow-Origin"] = origem
        resp.headers["Vary"] = "Origin"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp


@app.get("/saude")
def saude():
    return jsonify(ok=True)


@app.route("/nome/<codigo>", methods=["OPTIONS"])
def preflight(codigo):
    return "", 204


@app.get("/nome/<codigo>")
def obter_nome(codigo):
    if not gtin_valido(codigo):
        return jsonify(erro="código inválido"), 400

    db = banco()
    agora = time.time()
    aprovada = fonte_contribuicoes(codigo, VOTOS_MINIMOS)
    if aprovada:
        return jsonify(nome=aprovada[0], fonte=aprovada[1])
    linha = db.execute("SELECT nome, fonte, quando FROM produtos WHERE codigo = ?", (codigo,)).fetchone()
    if linha:
        nome, fonte, quando = linha
        validade = (DIAS_ACHADO if nome else DIAS_NAO_ACHADO) * 86400
        if agora - quando < validade:
            if nome:
                return jsonify(nome=nome, fonte=fonte)
            achado = fonte_contribuicoes(codigo)
            if achado:
                return jsonify(nome=achado[0], fonte=achado[1])
            return jsonify(nome=None), 404

    falhou = False
    achado = None
    for fonte in (fonte_abertas, fonte_cosmos):
        try:
            achado = fonte(codigo)
        except Exception:
            falhou = True
            continue
        if achado:
            break

    if achado:
        db.execute("INSERT OR REPLACE INTO produtos VALUES (?, ?, ?, ?)", (codigo, achado[0], achado[1], agora))
        db.commit()
        return jsonify(nome=achado[0], fonte=achado[1])

    if not falhou:  # todas responderam "não tenho": guarda para não perguntar de novo tão cedo
        db.execute("INSERT OR REPLACE INTO produtos VALUES (?, NULL, NULL, ?)", (codigo, agora))
        db.commit()

    achado = fonte_contribuicoes(codigo)
    if achado:
        return jsonify(nome=achado[0], fonte=achado[1])
    if falhou:
        return jsonify(erro="fontes indisponíveis agora"), 503
    return jsonify(nome=None), 404


@app.get("/correcoes.json")
def correcoes():
    """Correções aprovadas (sem IP nem dados de quem mandou), para juntar na base do GitHub."""
    if not PERMITIR_CONTRIBUICOES:
        return jsonify(correcoes={}, votos_minimos=VOTOS_MINIMOS)
    linhas = banco().execute(
        "SELECT codigo, nome, COUNT(DISTINCT ip) AS votos, MAX(quando) AS ultimo"
        " FROM contribuicoes GROUP BY codigo, lower(nome)"
        " ORDER BY codigo, votos, ultimo"
    ).fetchall()
    escolhidas = {}
    for codigo, nome, votos, _ultimo in linhas:  # o último de cada código é o mais votado
        if votos >= VOTOS_MINIMOS:
            escolhidas[codigo] = nome
    return jsonify(correcoes=escolhidas, votos_minimos=VOTOS_MINIMOS)


@app.post("/nome/<codigo>")
def enviar_nome(codigo):
    if not PERMITIR_CONTRIBUICOES:
        return jsonify(erro="contribuições desligadas"), 403
    if not gtin_valido(codigo) or codigo.startswith("2") and len(codigo) == 13:
        return jsonify(erro="código inválido"), 400
    dados = request.get_json(silent=True) or {}
    nome = limpar_nome(dados.get("nome"))
    if len(nome) < 2:
        return jsonify(erro="nome inválido"), 400

    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip()
    db = banco()
    agora = time.time()
    recentes = db.execute(
        "SELECT COUNT(*) FROM contribuicoes WHERE ip = ? AND quando > ?", (ip, agora - 3600)
    ).fetchone()[0]
    if recentes >= LIMITE_CONTRIB_HORA:
        return jsonify(erro="muitos envios, tente mais tarde"), 429

    db.execute("INSERT INTO contribuicoes VALUES (?, ?, ?, ?)", (codigo, nome, ip, agora))
    db.commit()
    return jsonify(ok=True, quando=datetime.now(timezone.utc).isoformat())


if __name__ == "__main__":
    # Para testar no seu computador: python app.py  e abra http://127.0.0.1:5000/nome/7891000100103
    app.run(debug=True)
