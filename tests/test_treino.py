import pandas as pd
import pytest

from treino import escolher_limites, pesos, vereditos


@pytest.mark.parametrize("por_protagonista", [False, True])
def test_classes_pesam_igual_em_cada_idioma(por_protagonista):
    linhas = [("en", 1, 1.0)] * 50 + [("en", 0, 1.0)] * 2 + [("en", 0, 0.0)] * 8 + [("pt", 1, None)] * 5 + [("pt", 0, None)] * 20
    df = pd.DataFrame(linhas, columns=["idioma", "publico_feminino", "protagonista_feminina"]).assign(texto="x")
    soma = pd.Series(pesos(df, por_protagonista=por_protagonista)).groupby([df.idioma, df.publico_feminino]).sum()
    assert soma["en", 0] == pytest.approx(soma["en", 1])
    assert soma["pt", 0] == pytest.approx(soma["pt", 1])


def test_paises_tambem_ficam_equilibrados():
    linhas = [("en", 1, "KR")] * 9 + [("en", 0, "KR")] * 3 + [("en", 1, "JP")] * 10 + [("en", 0, "JP")] * 10
    df = pd.DataFrame(linhas, columns=["idioma", "publico_feminino", "pais"]).assign(texto="x", protagonista_feminina=None)
    soma = pd.Series(pesos(df)).groupby([df.pais, df.publico_feminino]).sum()
    assert soma["KR", 0] == pytest.approx(soma["KR", 1])


def test_limites_e_vereditos():
    y, p = [0, 0, 0, 1, 1, 1], [0.1, 0.2, 0.3, 0.7, 0.8, 0.9]
    limites = escolher_limites(y, p)
    assert limites == (0.5, 0.5)
    assert vereditos(y, p, limites)["femininas_que_passam"] == 0
