"""Público por quem lê, com leitores simulados."""
import json

import numpy as np
import pytest

import publico


def simular(rng, obras=120, leitores=400):
    """Metade dos leitores prefere cada público; todos leem um pouco de tudo."""
    linhas = []
    for u in range(leitores):
        chance = np.where(np.arange(obras) % 2 == u % 2, 0.25, 0.04)
        linhas += [(u, m, 0, 1) for m in np.flatnonzero(rng.random(obras) < chance)]
    return np.array(linhas)


def catalogo(n):
    return {i: {"demografia": ["Josei" if i % 2 else "Seinen"], "publico": i % 2, "pais": "KR" if i % 5 == 0 else "JP",
                "protagonista": None, "bl_gl": False, "romance": True, "grupo": f"g{i}"} for i in range(n)}


def test_quem_le_separa_obras_sem_rotulo():
    obras = catalogo(90)  # as 30 restantes não têm demografia
    prob, limites, relatorio = publico.treinar(obras, simular(np.random.default_rng(0)))
    sem_rotulo = [i for i in range(90, 120) if i in prob]
    assert len(sem_rotulo) > 25
    assert np.mean([(prob[i] >= 0.5) == (i % 2 == 1) for i in sem_rotulo]) > 0.9
    assert limites[0] <= limites[1] and relatorio["teste"]["todas"]["auc"] > 0.9


def test_bl_gl_nao_entra_no_treino():
    obras = catalogo(90)
    for i in range(0, 40):
        obras[i]["bl_gl"] = True
    _, _, relatorio = publico.treinar(obras, simular(np.random.default_rng(0)))
    assert relatorio["obras"] == 50


def test_ler_obras_junta_as_fontes(tmp_path, monkeypatch):
    def base(i, demografia, tipo="manhwa", generos=("Romance",)):
        return {"ids": {"anilist": i}, "titulo": f"T{i}", "titulos_alternativos": [], "tipo": tipo,
                "demografia": demografia, "generos": list(generos), "temas": []}

    def anilist(i, tags, relacionada=None):
        return {"id": i, "title": {"romaji": f"T{i}"}, "genres": ["Romance"], "countryOfOrigin": "KR",
                "tags": [{"name": t, "rank": 90} for t in tags],
                "relations": {"edges": [{"relationType": "SEQUEL", "node": {"id": relacionada}}] if relacionada else []}}

    linhas = [base(1, ["josei"]), base(2, ["Seinen"]), base(None, ["Seinen"]), base(4, [])]
    (tmp_path / "comix.jsonl").write_text("\n\n" + json.dumps(base(1, ["Shounen"])), encoding="utf-8")
    (tmp_path / "mangadex.jsonl").write_text("\n".join(map(json.dumps, linhas)) + "\n{cortada", encoding="utf-8")
    (tmp_path / "al.jsonl").write_text(json.dumps(anilist(2, ["Josei"], relacionada=1)), encoding="utf-8")
    (tmp_path / "cand.json").write_text(json.dumps([anilist(1, ["Boys' Love"])]), encoding="utf-8")
    monkeypatch.setattr(publico, "ANILIST", tmp_path / "al.jsonl")
    monkeypatch.setattr(publico, "CANDIDATAS", tmp_path / "cand.json")
    obras = publico.ler_obras(tmp_path)
    assert set(obras) == {1, 2}
    assert obras[1]["demografia"] == ["Josei"] and obras[1]["bl_gl"]  # MangaDex vale mais que Comix
    assert obras[2]["publico"] == 1  # a AniList vale mais que a base
    assert obras[1]["grupo"] == obras[2]["grupo"]


def test_sem_arquivo_segue_so_com_a_sinopse(tmp_path, monkeypatch):
    monkeypatch.setattr(publico, "PUBLICO", tmp_path / "nada.json")
    assert publico.carregar() == {"demografia": {}, "leitores": {}, "limites": None}


def test_pesos_igualam_os_publicos_por_pais():
    y, pais = np.array([0, 1, 1, 1, 0, 1]), np.array(["KR"] * 4 + ["JP"] * 2)
    w = publico.pesos(y, pais)
    assert w[:1].sum() == pytest.approx(w[1:4].sum())
