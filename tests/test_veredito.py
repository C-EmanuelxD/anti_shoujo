"""A regra do veredito, sem modelo, arquivos nem internet."""
import pytest

import veredito
from classificador import pela_probabilidade


def obra(tags=(), generos=("Romance",), id=1, rank=90):
    return {"id": id, "description": "s", "genres": list(generos), "tags": [{"name": t, "rank": rank} for t in tags]}


def decidir(o, sinopse="feminino", demografia=(), leitores=None, aviso=None):
    return veredito.decidir(o, {"veredito": sinopse, "aviso": aviso, "limites": [0.3, 0.7]}, {
        "demografia": {1: list(demografia)} if demografia else {},
        "leitores": {} if leitores is None else {1: leitores}, "limites": [0.2, 0.8]})


def test_limites_pertencem_ao_veredito():
    assert [pela_probabilidade(p, [0.3, 0.7]) for p in (0.3, 0.31, 0.69, 0.7)] == ["masculino", "incerto", "incerto", "feminino"]


@pytest.mark.parametrize("tags, extra, esperado", [
    (["Seinen"], {"leitores": 0.99, "demografia": ["Josei"]}, ("masculino", "demografia oficial")),  # AniList antes da base
    ([], {"leitores": 0.01, "demografia": ["Josei"]}, ("feminino", "demografia oficial")),
    (["Seinen", "Josei"], {"leitores": 0.01}, ("masculino", "leitores")),  # demografia dos dois lados não decide
    ([], {"leitores": 0.5}, ("incerto", "leitores")),
    ([], {}, ("feminino", "texto")),
])
def test_ordem_das_fontes(tags, extra, esperado):
    r = decidir(obra(tags), **extra)
    assert (r["veredito"], r["origem_veredito"]) == esperado


def test_demografia_com_poucos_votos_nao_vale():
    assert decidir(obra(["Seinen"], rank=49))["origem_veredito"] == "texto"


def test_so_reprova_com_certeza():
    assert decidir(obra())["reprovada"] is True
    assert decidir(obra(generos=["Action"]))["reprovada"] is False  # palpite pela sinopse fora do romance
    assert decidir(obra(generos=["Action"]), leitores=0.9)["reprovada"] is True
    assert decidir(obra(["Josei"], ["Action"]))["reprovada"] is True
    assert decidir(obra(), sinopse="incerto")["reprovada"] is False
    # Protagonista feminina, sozinha, não reprova.
    assert decidir(obra(["Female Protagonist"]), sinopse="masculino")["reprovada"] is False


def test_avisos_so_falam_da_sinopse():
    assert decidir(obra(generos=["Action"]), aviso="Curto.")["aviso"].startswith("Curto. Não é romance")
    assert decidir(obra(generos=["Action"]), aviso="Curto.", leitores=0.1)["aviso"] is None
    assert "BL/GL" in decidir(obra(["Yuri"]), leitores=0.1)["aviso"]
