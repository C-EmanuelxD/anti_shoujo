"""Público das obras que estão na AniList, sem depender da sinopse.

Gera data/publico.json com:
- demografia oficial de obras em que a AniList não informa (base de mangás)
- estimativa por quem lê: obras para homens e para mulheres têm leitores
  diferentes, e isso funciona até com protagonista feminina

Precisa de data/leitores.npz (src/leitores.py) e da base `obter_base_mangas`.
Uso: python src/publico.py
"""
import json
from functools import lru_cache

import numpy as np
import scipy.sparse as sp
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.utils.extmath import randomized_svd

from candidatas import CANDIDATAS
from leitores import LEITORES
from monta_dataset import PASTA_DADOS
from pre_proc import (ANILIST, BASE, FEMININAS, MASCULINAS, PAISES, Grupos, divisao, eh_bl_gl, eh_romance_da_base,
                      id_anilist_da_base, ler_jsonl, linhas_da_base, rotulo_protagonista, rotulo_publico,
                      tags_confiaveis, titulos_da_base)
from treino import escolher_limites, metricas, vereditos

PUBLICO = PASTA_DADOS / "publico.json"
MINIMO_LEITORES = 3
FATORES = 64
PESO_MAXIMO = 8


def ler_obras(base=BASE):
    """Demografia, país, protagonista e franquia de cada obra com ID da AniList."""
    obras, grupos = {}, Grupos()
    for nome in ("comix.jsonl", "mangadex.jsonl"):  # a segunda prevalece
        for o in linhas_da_base(base / nome):
            i = id_anilist_da_base(o)
            if i is None:
                continue
            for t in titulos_da_base(o):
                grupos.unir(f"al{i}", "titulo:" + t)
            demografia = sorted({d.capitalize() for d in o["demografia"]
                                 if d.lower() in FEMININAS | MASCULINAS})
            if demografia:
                obras[i] = {"demografia": demografia, "pais": PAISES.get(o["tipo"], "JP"), "protagonista": None,
                            "bl_gl": eh_bl_gl(o["generos"] + o["temas"]),
                            "romance": eh_romance_da_base(o)}
    for o in ler_jsonl(ANILIST) + json.loads(CANDIDATAS.read_text(encoding="utf-8")):
        chave, tags = f"al{o['id']}", tags_confiaveis(o["tags"])
        for r in o["relations"]["edges"]:
            if r["relationType"] != "CHARACTER":
                grupos.unir(chave, f"al{r['node']['id']}")
        for t in filter(None, o["title"].values()):
            grupos.unir(chave, "titulo:" + t.lower().strip())
        oficial = sorted(t.capitalize() for t in tags & (FEMININAS | MASCULINAS))
        if oficial or o["id"] in obras:
            anterior = obras.get(o["id"], {})
            obras[o["id"]] = {"demografia": oficial or anterior["demografia"], "pais": o["countryOfOrigin"],
                              "protagonista": rotulo_protagonista(o["tags"]),
                              "bl_gl": eh_bl_gl(tags) or anterior.get("bl_gl", False),
                              "romance": "Romance" in o["genres"]}
    for i, o in obras.items():
        o["publico"], o["grupo"] = rotulo_publico(o["demografia"]), grupos.achar(f"al{i}")
    return obras


def pesos(y, pais):
    """Os dois públicos pesam igual dentro de cada país."""
    w = np.ones(len(y))
    for p in set(pais):
        for c in (0, 1):
            m = (pais == p) & (y == c)
            w[m] = (pais == p).sum() / (2 * max(m.sum(), 1))
    return np.minimum(w, PESO_MAXIMO)


class Leitores:
    """Descreve cada obra por quem a lê e aprende o que separa os públicos."""

    def __init__(self, registros):
        self.ids, coluna = np.unique(registros[:, 1], return_inverse=True)
        self.R = sp.csr_matrix((np.ones(len(coluna), np.float32), (registros[:, 0], coluna)),
                               shape=(registros[:, 0].max() + 1, len(self.ids)))
        self.lidos = np.asarray(self.R.sum(0)).ravel()
        por_leitor = np.asarray(self.R.sum(1)).ravel()
        uteis = np.flatnonzero(self.lidos >= MINIMO_LEITORES)
        # Quem lê de tudo e obras que todos leem dizem menos sobre o público.
        W = (sp.diags(1 / np.sqrt(por_leitor + 1)) @ self.R
             @ sp.diags(np.log(self.R.shape[0] / (self.lidos + 1))))[:, uteis].astype(np.float32)
        k = min(FATORES, min(W.shape) - 1)
        _, valores, V = randomized_svd(W, k, random_state=0)
        V = V.T * valores
        self.F = np.zeros((len(self.ids), k), np.float32)
        self.F[uteis] = V / (np.linalg.norm(V, axis=1, keepdims=True) + 1e-9)

    def ajustar(self, treino, y, pais):
        self.lr_ = LogisticRegression(C=10, max_iter=1000).fit(self.F[treino], y, sample_weight=pesos(y, pais))
        centro = np.average(y, weights=pesos(y, pais))
        lidas = self.R[:, treino]
        gosto = (lidas @ (y - centro).astype(np.float32)) / (np.asarray(lidas.sum(1)).ravel() + 5)
        self.publico_leitores_ = (self.R.T @ gosto) / (self.lidos + 1)
        return self

    def sinais(self, i):
        return np.column_stack([self.lr_.decision_function(self.F[i]), 10 * self.publico_leitores_[i]])


def avaliar(y, p, limites, filtros):
    return {k: {**metricas(y[m], p[m]), **vereditos(y[m], p[m], limites)}
            for k, m in filtros.items() if len(set(y[m])) > 1}


def treinar(obras, registros, precisao=0.95):
    """Escolhe e mede sem o teste; depois treina com tudo para gravar."""
    L = Leitores(registros)
    linhas = np.array([k for k, i in enumerate(L.ids) if L.lidos[k] >= MINIMO_LEITORES and int(i) in obras
                       and obras[int(i)]["publico"] is not None and not obras[int(i)]["bl_gl"]])
    dados = [obras[int(L.ids[k])] for k in linhas]
    y, pais, grupo = (np.array([o[c] for o in dados]) for c in ("publico", "pais", "grupo"))
    romance = np.array([o["romance"] for o in dados])
    prot = np.array([-1 if o["protagonista"] is None else o["protagonista"] for o in dados])
    teste = np.array([divisao(g) == "teste" for g in grupo])

    def fora_da_amostra(uso):
        s = np.zeros((len(y), 2))
        for a, b in GroupKFold(5).split(uso, groups=grupo[uso]):
            a, b = uso[a], uso[b]
            s[b] = L.ajustar(linhas[a], y[a], pais[a]).sinais(linhas[b])
        return s, LogisticRegression().fit(s[uso], y[uso], sample_weight=pesos(y[uso], pais[uso]))

    filtros = {"todas": np.ones(len(y), bool), "romances": romance,
               "romances_protagonista_fem": romance & (prot == 1), "romances_protagonista_masc": romance & (prot == 0),
               **{p: pais == p for p in ("JP", "KR", "CN")}}
    uso = np.flatnonzero(~teste)
    s, juncao = fora_da_amostra(uso)
    p = juncao.predict_proba(s)[:, 1]
    limites = escolher_limites(y[uso], p[uso], precisao, pesos(y[uso], pais[uso]))
    validacao = avaliar(y, p, limites, {k: m & ~teste for k, m in filtros.items()})
    L.ajustar(linhas[uso], y[uso], pais[uso])
    p_te = np.zeros(len(y))
    p_te[teste] = juncao.predict_proba(L.sinais(linhas[teste]))[:, 1]
    relatorio = {"obras": len(y), "limites": limites, "validacao": validacao,
                 "teste": avaliar(y, p_te, limites, {k: m & teste for k, m in filtros.items()})}

    _, juncao = fora_da_amostra(np.arange(len(y)))
    L.ajustar(linhas, y, pais)
    todas = np.flatnonzero(L.lidos >= MINIMO_LEITORES)
    final = juncao.predict_proba(L.sinais(todas))[:, 1]
    return {int(L.ids[k]): round(float(v), 3) for k, v in zip(todas, final)}, limites, relatorio


@lru_cache(maxsize=1)
def _ler(_versao):
    d = json.loads(PUBLICO.read_text(encoding="utf-8"))
    return {**d, "demografia": {int(k): v for k, v in d["demografia"].items()},
            "leitores": {int(k): v for k, v in d["leitores"].items()}}


def carregar():
    """Vazio se o arquivo não existir: a análise segue só com a sinopse."""
    if not PUBLICO.exists():
        return {"demografia": {}, "leitores": {}, "limites": None}
    return _ler(PUBLICO.stat().st_mtime_ns)


if __name__ == "__main__":
    obras = ler_obras()
    prob, limites, relatorio = treinar(obras, np.load(LEITORES)["x"])
    tmp = PUBLICO.with_suffix(".tmp")
    tmp.write_text(json.dumps({"limites": limites, "relatorio": relatorio, "leitores": prob, "demografia": {
        i: o["demografia"] for i, o in obras.items() if o["publico"] is not None}}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(PUBLICO)
    print("limites", limites, "| obras com estimativa", len(prob), "| com demografia", len(obras))
    for parte in ("validacao", "teste"):
        for k, r in relatorio[parte].items():
            print(parte, k, r)
