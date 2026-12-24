"""Coleta listas públicas de leitores da AniList. Gera data/leitores.npz.

Guarda só (leitor, obra, nota, situação), com um número qualquer no lugar do
leitor: nenhum nome ou ID de usuário é gravado. Uso: python src/leitores.py
"""
import json
import random

import numpy as np
import requests
import scipy.sparse as sp

import biblioteca
from candidatas import CANDIDATAS
from monta_dataset import ErroColeta, PASTA_DADOS

LEITORES = PASTA_DADOS / "leitores.npz"
OBRAS_SORTEADAS = 160
MAXIMO_LEITORES = 2400
MINIMO_NOTAS = 20  # quem avaliou menos que isso diz pouco
SITUACOES = {"CURRENT": 0, "COMPLETED": 1, "REPEATING": 1, "DROPPED": 2, "PAUSED": 3, "PLANNING": 4}
SUAVIZACAO = 20  # segura a semelhança de obras com poucos leitores


def _consultar(sessao, corpo):
    try:
        return biblioteca.consultar(sessao, "{" + corpo + "}", {})
    except ErroColeta as e:  # um bloco perdido não invalida a coleta
        print(f"Bloco ignorado: {str(e)[:120]}", flush=True)
        return {}


def achar_leitores(sessao, ids, rng):
    """Leitores de obras sorteadas. As notas do usuário não entram na escolha."""
    obras, achados = rng.sample(ids, min(OBRAS_SORTEADAS, len(ids))), set()
    for i in range(0, len(obras), 4):
        blocos = _consultar(sessao, " ".join(
            f"m{k}: Page(page: {rng.randint(1, 4)}, perPage: 50) {{ mediaList(mediaId: {m}, type: MANGA)"
            " { userId score(format: POINT_100) } }" for k, m in enumerate(obras[i:i + 4])))
        achados |= {x["userId"] for b in blocos.values() for x in b["mediaList"] if x["score"] > 0}
    achados = sorted(achados)
    rng.shuffle(achados)
    return achados[:MAXIMO_LEITORES]


def linhas_do_leitor(numero, listas):
    obras = {x["mediaId"]: (x["score"], SITUACOES.get(x["status"], 0)) for l in listas for x in l["entries"]}
    if sum(nota > 0 for nota, _ in obras.values()) < MINIMO_NOTAS:
        return []
    return [(numero, m, nota, s) for m, (nota, s) in obras.items() if s != SITUACOES["PLANNING"]]


def coletar():
    rng, linhas, uteis = random.Random(7), [], 0
    ids = {o["id"] for o in json.loads(CANDIDATAS.read_text(encoding="utf-8"))}
    ids |= {o["id_anilist"] for o in biblioteca.carregar() if o["nota"] is not None and o["id_anilist"]}
    with requests.Session() as sessao:
        leitores = achar_leitores(sessao, sorted(ids), rng)
        for i in range(0, len(leitores), 8):
            blocos = _consultar(sessao, " ".join(
                f"u{k}: MediaListCollection(userId: {u}, type: MANGA)"
                " { lists { entries { mediaId status score(format: POINT_100) } } }"
                for k, u in enumerate(leitores[i:i + 8])))
            for b in filter(None, blocos.values()):
                novas = linhas_do_leitor(uteis, b["lists"])
                linhas += novas
                uteis += bool(novas)
            if i % 400 == 0:
                print(f"{i}/{len(leitores)} leitores", flush=True)
    return np.array(linhas, dtype=np.int32)


class Coleitura:
    """Obras lidas pelas mesmas pessoas que leram as preferidas do usuário."""

    def __init__(self, ids, registros=None):
        """`ids` são os IDs das obras na AniList, na ordem em que serão pontuadas."""
        if registros is None:
            registros = np.load(LEITORES)["x"]
        self.unicos = {id: n for n, id in enumerate(dict.fromkeys(ids))}
        self.coluna = np.array([self.unicos[id] for id in ids])
        registros = registros[np.isin(registros[:, 1], [i for i in self.unicos])]
        obra = [self.unicos[m] for m in registros[:, 1].tolist()]
        leu = sp.csr_matrix((np.ones(len(obra)), (registros[:, 0], obra)),
                            shape=(registros[:, 0].max(initial=0) + 1, len(self.unicos)))
        total = np.asarray(leu.sum(0)).ravel() + SUAVIZACAO
        self.semelhanca = (leu.T @ leu).toarray() / np.sqrt(np.outer(total, total))
        np.fill_diagonal(self.semelhanca, 0)
        self.soma = np.maximum(self.semelhanca.sum(1), 1e-6)

    def prever(self, sementes, pesos):
        """Proximidade de cada obra com as `sementes` (posições em `ids`)."""
        s = self.semelhanca[:, self.coluna[sementes]] @ np.asarray(pesos, dtype=float)
        return (s / self.soma)[self.coluna]

    def mais_lida_com(self, sementes):
        """Para cada obra, a posição em `sementes` da mais lida junto; -1 se nenhuma."""
        s = self.semelhanca[np.ix_(self.coluna, self.coluna[sementes])]
        return np.where(s.max(axis=1) > 0, s.argmax(axis=1), -1)


if __name__ == "__main__":
    registros = coletar()
    if not len(registros):
        raise SystemExit("Nenhum leitor coletado. Tente de novo mais tarde.")
    tmp = LEITORES.with_name("leitores_tmp.npz")
    np.savez_compressed(tmp, x=registros)
    tmp.replace(LEITORES)
    print(f"{registros[:, 0].max() + 1} leitores e {len(registros)} leituras em {LEITORES}")
