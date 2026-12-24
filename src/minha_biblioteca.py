"""Obras adicionadas pela página, guardadas à parte do backup do Mihon.

Assim, reler o backup nunca apaga o que foi adicionado aqui. Se a mesma obra
aparecer depois na biblioteca do Mihon, vale a do Mihon.
"""
import json
import threading

import requests

import biblioteca
from mihon import CATEGORIA_A_LER, CATEGORIA_LARGADAS, NOTAS
from monta_dataset import PASTA_DADOS

ARQUIVO = PASTA_DADOS / "minha_biblioteca.json"
_trava = threading.Lock()


def _ler():
    return json.loads(ARQUIVO.read_text(encoding="utf-8")) if ARQUIVO.exists() else []


def _gravar(obras):
    tmp = ARQUIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(obras, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ARQUIVO)


def _do_mihon():
    try:
        return [o for o in biblioteca.carregar() if o["na_biblioteca"]]
    except FileNotFoundError:
        return []


def ids_mihon():
    return {o["id_anilist"] for o in _do_mihon() if o["id_anilist"]}


def adicionadas():
    do_mihon = ids_mihon()
    return [o for o in _ler() if o["id"] not in do_mihon]


def situacoes():
    """{id da AniList: "mihon" ou "pagina"} para as obras já guardadas."""
    return {**{o["id"]: "pagina" for o in _ler()}, **{i: "mihon" for i in ids_mihon()}}


def adicionar(id_anilist):
    """Devolve False se a obra não existe. Adicionar de novo não duplica."""
    if id_anilist in situacoes():
        return True
    with requests.Session() as sessao:
        obra = biblioteca.detalhar(sessao, [id_anilist]).get(id_anilist)
    if obra is None:
        return False
    with _trava:
        obras = _ler()
        if all(o["id"] != id_anilist for o in obras):
            _gravar([obra, *obras])
    return True


def remover(id_anilist):
    """Só remove o que foi adicionado pela página."""
    with _trava:
        obras = _ler()
        restantes = [o for o in obras if o["id"] != id_anilist]
        if len(restantes) == len(obras):
            return False
        _gravar(restantes)
    return True


def entregar():
    """Tira daqui o que já chegou ao Mihon.

    Sem isto, uma obra removida depois no Mihon seria enviada a ele de novo.
    """
    with _trava:
        do_mihon, obras = ids_mihon(), _ler()
        restantes = [o for o in obras if o["id"] not in do_mihon]
        if len(restantes) < len(obras):
            _gravar(restantes)


def como_itens():
    """No mesmo formato das obras do backup, como "a ler"."""
    return [{"titulo": biblioteca.nome_exibido(o), "descricao": o["description"] or "", "generos": o["genres"],
             "categorias": [CATEGORIA_A_LER], "nota": None, "na_biblioteca": True, "id_anilist": o["id"],
             "capitulos_lidos": 0, "anilist": o} for o in adicionadas()]


def estado(categorias):
    if CATEGORIA_LARGADAS in categorias:
        return "dropados"
    if {"lendo", "semanal"} & set(categorias):
        return "lendo"
    return "ler" if CATEGORIA_A_LER in categorias else "lidos"


def listar():
    """Tudo que está na biblioteca, uma linha por obra."""
    linhas, vistos = [], set()
    for origem, itens in (("pagina", como_itens()), ("mihon", _do_mihon())):
        for o in itens:
            if o["id_anilist"] and o["id_anilist"] in vistos:
                continue
            vistos.add(o["id_anilist"])
            letras = [c for c in o["categorias"] if c in NOTAS]
            linhas.append({
                "titulo": o["titulo"], "estado": estado(o["categorias"]),
                "origem": "fora_do_mihon" if o.get("fora_do_mihon") else origem,
                "letra": max(letras, key=NOTAS.get, default=None),
                "capitulos_lidos": o["capitulos_lidos"],
                "anilist": o["anilist"], "descricao": o["descricao"], "id_anilist": o["id_anilist"]})
    return linhas
