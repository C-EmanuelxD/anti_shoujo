"""Banco SQLite com o que é seu: biblioteca, notas, sincronização e histórico.

Fica em data/biblioteca.db. Catálogo, sorteio e modelo continuam em arquivos,
porque são gerados pelo programa e lidos por inteiro.

Na primeira abertura, os arquivos JSON antigos são importados e guardados em
data/antes_do_sqlite.
"""
import json
import sqlite3
import time
from contextlib import contextmanager

from monta_dataset import PASTA_DADOS

BANCO = PASTA_DADOS / "biblioteca.db"
ESPERA = 30  # segundos, se outro programa estiver gravando
ESQUEMA = 1
TABELAS = """
CREATE TABLE anilist (
  id INTEGER PRIMARY KEY,
  dados TEXT NOT NULL              -- resposta da AniList, em JSON
);
CREATE TABLE obras (               -- o que veio do Mihon, inclusive histórico
  n INTEGER PRIMARY KEY,
  titulo TEXT NOT NULL,
  id_anilist INTEGER,              -- vazio quando a AniList não reconhece a obra
  descricao TEXT NOT NULL,
  generos TEXT NOT NULL,           -- lista em JSON
  categorias TEXT NOT NULL,        -- lista em JSON
  nota INTEGER,
  na_biblioteca INTEGER NOT NULL,
  capitulos_lidos INTEGER NOT NULL,
  situacao TEXT CHECK (situacao IN ('fora_do_mihon', 'tirada_daqui')),
  ligacao TEXT,
  semelhanca REAL,
  mais_parecida TEXT
);
CREATE TABLE adicionadas (         -- pela página, até chegarem ao Mihon
  n INTEGER PRIMARY KEY,
  id_anilist INTEGER NOT NULL UNIQUE
);
CREATE TABLE historico (
  n INTEGER PRIMARY KEY,
  em REAL NOT NULL,                -- segundos desde 1970
  origem TEXT NOT NULL,            -- 'app', 'backup' ou 'pagina'
  titulo TEXT NOT NULL,
  id_anilist INTEGER,
  mudanca TEXT NOT NULL,           -- 'nota', 'entrou' ou 'saiu'
  antes INTEGER,
  depois INTEGER
);
CREATE TABLE estado (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""
SITUACOES = ("fora_do_mihon", "tirada_daqui")
OPCIONAIS = ("ligacao", "semelhanca", "mais_parecida")


def _json(valor):
    return json.dumps(valor, ensure_ascii=False)


@contextmanager
def abrir(escrever=False):
    """Uma transação: ou tudo que foi feito dentro dela vale, ou nada."""
    BANCO.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(BANCO, timeout=ESPERA, isolation_level=None)
    try:
        con.row_factory = sqlite3.Row
        if con.execute("PRAGMA user_version").fetchone()[0] < ESQUEMA:
            _criar(con)
        con.execute("BEGIN IMMEDIATE" if escrever else "BEGIN")
        try:
            yield con
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
    finally:
        con.close()


# --- Leitura e gravação ------------------------------------------------------

def ler_estado(con, chave, padrao=None):
    linha = con.execute("SELECT valor FROM estado WHERE chave = ?", (chave,)).fetchone()
    return json.loads(linha[0]) if linha else padrao


def gravar_estado(con, **valores):
    con.executemany("INSERT OR REPLACE INTO estado VALUES (?, ?)", [(k, _json(v)) for k, v in valores.items()])


def guardar_anilist(con, obra):
    con.execute("INSERT OR REPLACE INTO anilist VALUES (?, ?)", (obra["id"], _json(obra)))


def ler_obras(con):
    obras = []
    for r in con.execute("SELECT o.*, a.dados FROM obras o LEFT JOIN anilist a ON a.id = o.id_anilist ORDER BY o.n"):
        o = {"titulo": r["titulo"], "descricao": r["descricao"], "generos": json.loads(r["generos"]),
             "categorias": json.loads(r["categorias"]), "nota": r["nota"], "na_biblioteca": bool(r["na_biblioteca"]),
             "id_anilist": r["id_anilist"], "capitulos_lidos": r["capitulos_lidos"],
             # Uma cópia por obra: quem usa estes dados pode alterá-los.
             "anilist": json.loads(r["dados"]) if r["dados"] else None}
        o.update({c: r[c] for c in OPCIONAIS if r[c] is not None})
        if r["situacao"]:
            o[r["situacao"]] = True
        obras.append(o)
    return obras


def gravar_obras(con, obras):
    """Troca a biblioteca inteira pela nova."""
    con.execute("DELETE FROM obras")
    for o in obras:
        if o.get("anilist"):
            guardar_anilist(con, o["anilist"])
    con.executemany(
        "INSERT INTO obras (titulo, id_anilist, descricao, generos, categorias, nota, na_biblioteca, capitulos_lidos,"
        " situacao, ligacao, semelhanca, mais_parecida) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(o["titulo"], o["id_anilist"], o["descricao"], _json(o["generos"]), _json(o["categorias"]), o["nota"],
          o["na_biblioteca"], o["capitulos_lidos"], next((s for s in SITUACOES if o.get(s)), None),
          *(o.get(c) for c in OPCIONAIS)) for o in obras])
    con.execute("DELETE FROM anilist WHERE id NOT IN (SELECT id_anilist FROM obras WHERE id_anilist IS NOT NULL)"
                " AND id NOT IN (SELECT id_anilist FROM adicionadas)")
    marcar_mudanca(con)


def marcar_mudanca(con):
    """A página compara este número para saber se deve recarregar a lista."""
    gravar_estado(con, versao=ler_estado(con, "versao", 0) + 1)


def ler_adicionadas(con):
    """A mais recente primeiro."""
    return [json.loads(r[0]) for r in con.execute(
        "SELECT a.dados FROM adicionadas p JOIN anilist a ON a.id = p.id_anilist ORDER BY p.n DESC")]


def adicionar(con, obra):
    guardar_anilist(con, obra)
    con.execute("INSERT OR IGNORE INTO adicionadas (id_anilist) VALUES (?)", (obra["id"],))


def tirar_entregues(con):
    """Tira das adicionadas o que está no Mihon. Sem isto, removê-la lá a traria de volta."""
    con.execute("DELETE FROM adicionadas WHERE id_anilist IN"
                " (SELECT id_anilist FROM obras WHERE na_biblioteca AND id_anilist IS NOT NULL)")


# --- Histórico ---------------------------------------------------------------

def anotar(con, origem, titulo, id_anilist, mudanca, antes=None, depois=None):
    con.execute("INSERT INTO historico (em, origem, titulo, id_anilist, mudanca, antes, depois) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (time.time(), origem, titulo, id_anilist, mudanca, antes, depois))


def _por_obra(obras):
    """A mesma obra pode vir de várias fontes: "largada" prevalece, como no perfil de gosto."""
    unicas = {}
    for o in obras:
        u = unicas.setdefault(o["id_anilist"] or o["titulo"], {"titulo": o["titulo"], "id": o["id_anilist"], "notas": [], "tem": False})
        u["notas"] += [] if o["nota"] is None else [o["nota"]]
        u["tem"] |= o["na_biblioteca"] and not o.get("fora_do_mihon")
    for u in unicas.values():
        u["nota"] = None if not u["notas"] else 0 if 0 in u["notas"] else max(u["notas"])
    return unicas


def anotar_diferencas(con, anteriores, novas, origem):
    if not anteriores:
        return  # a primeira carga não é uma mudança
    antes, depois = _por_obra(anteriores), _por_obra(novas)
    # Uma obra sem ligação com a AniList pode ganhar uma depois.
    sem_id = {u["titulo"]: c for c, u in antes.items() if not u["id"]}
    vistas = set()
    for chave, d in depois.items():
        chave_antiga = chave if chave in antes else sem_id.get(d["titulo"])
        vistas.add(chave_antiga)
        a = antes.get(chave_antiga, {"nota": None, "tem": False})
        if a["tem"] != d["tem"]:
            anotar(con, origem, d["titulo"], d["id"], "entrou" if d["tem"] else "saiu")
        if a["nota"] != d["nota"]:
            anotar(con, origem, d["titulo"], d["id"], "nota", a["nota"], d["nota"])
    for chave, a in antes.items():
        if chave not in vistas and a["tem"]:
            anotar(con, origem, a["titulo"], a["id"], "saiu", a["nota"])


# --- Criação e migração ------------------------------------------------------

def _antigo(nome):
    arquivo = BANCO.parent / nome
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else None


def _criar(con):
    antigos = ("biblioteca.json", "minha_biblioteca.json", "sincronizacao.json", "mihon_recebido.json")
    con.execute("BEGIN IMMEDIATE")
    try:
        if con.execute("PRAGMA user_version").fetchone()[0] >= ESQUEMA:
            con.execute("ROLLBACK")  # outro programa criou enquanto este esperava
            return
        for comando in TABELAS.split(";"):
            con.execute(comando)
        guardada, adicionadas, config, recebido = map(_antigo, antigos)
        for o in reversed(adicionadas or []):
            adicionar(con, o)
        if guardada:
            gravar_obras(con, guardada["obras"])
            gravar_estado(con, backup=guardada["backup"], dados_de=guardada.get("dados_de"))
            if ler_obras(con) != [{k: v for k, v in o.items() if v is not None or k not in OPCIONAIS}
                                  for o in guardada["obras"]]:
                raise RuntimeError("A biblioteca importada ficou diferente do arquivo antigo. Nada foi alterado.")
        if len(ler_adicionadas(con)) != len(adicionadas or []):
            raise RuntimeError("Faltaram obras adicionadas pela página. Nada foi alterado.")
        gravar_estado(con, **(config or {}), **({"recebido": recebido} if recebido else {}))
        con.execute(f"PRAGMA user_version = {ESQUEMA}")
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    copia = BANCO.parent / "antes_do_sqlite"
    for arquivo in filter(lambda a: a.exists(), (BANCO.parent / n for n in antigos)):
        copia.mkdir(exist_ok=True)
        arquivo.replace(copia / arquivo.name)
