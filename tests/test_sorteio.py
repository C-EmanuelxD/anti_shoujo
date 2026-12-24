import gzip
import json

import numpy as np
import pytest

import biblioteca as bib
import gosto
import leitores
import mihon


def varint(n):
    b = b""
    while True:
        n, r = n >> 7, n & 127
        b += bytes([r | (128 if n else 0)])
        if not n:
            return b


def campo(n, v):
    if isinstance(v, int):
        return varint(n << 3) + varint(v)
    v = v.encode() if isinstance(v, str) else v
    return varint(n << 3 | 2) + varint(len(v)) + v


def obra_bin(titulo, cats, favorita=1, anilist=None, empacotado=False):
    b = campo(3, titulo) + campo(6, "sinopse") + campo(7, "Ação") + campo(100, favorita)
    b += campo(17, b"".join(map(varint, cats))) if empacotado else b"".join(campo(17, c) for c in cats)
    if anilist:
        b += campo(18, campo(1, 2) + campo(100, anilist))
    return campo(1, b + campo(16, campo(4, 1)) + campo(16, campo(4, 0)))


@pytest.fixture
def backup(tmp_path):
    cats = ["lendo", "a ler", "droped hard", "S", "B"]
    b = b"".join(campo(2, campo(1, n) + campo(2, i)) for i, n in enumerate(cats))
    b += obra_bin("Boa", [0, 3], anilist=77) + obra_bin("Largada", [2, 4], empacotado=True)
    b += obra_bin("Futura", [1]) + obra_bin("Historico", [], favorita=0) + campo(104, b"\xff\xffsenha")
    f = tmp_path / "x.tachibk"
    f.write_bytes(gzip.compress(b))
    return f


def test_le_backup_e_ignora_preferencias(backup):
    boa, largada, futura, hist = obras = mihon.ler_backup(backup)
    assert (boa["nota"], boa["id_anilist"], boa["capitulos_lidos"], boa["categorias"]) == (5, 77, 1, ["lendo", "S"])
    assert largada["nota"] == 0  # "droped hard" vence a letra B
    assert futura["nota"] is None and not hist["na_biblioteca"]
    assert "senha" not in json.dumps(obras)


def test_backup_mais_recente_ou_erro(tmp_path):
    with pytest.raises(FileNotFoundError):
        mihon.backup_mais_recente(tmp_path)


def media(id, romaji, ingles=None, formato="MANGA", **k):
    return {"id": id, "title": {"romaji": romaji, "english": ingles}, "synonyms": [], "format": formato,
            "genres": ["Action"], "tags": [], "countryOfOrigin": "KR", "meanScore": 70,
            "relations": {"edges": []}, "description": "d", **k}


def test_casamento_de_titulos():
    opcoes = [media(1, "Na Honjaman Level Up", "Solo Leveling", "NOVEL"), media(2, "Na Honjaman Level Up", "Solo Leveling")]
    s, m = bib.melhor_correspondencia("Solo Leveling (Colored)", opcoes)
    assert s == 1 and m["id"] == 2
    s, m = bib.melhor_correspondencia("Coisa Alguma – Solo Leveling", opcoes)
    assert s == 1
    assert bib.melhor_correspondencia("Wolf Falls in Love with Moon", opcoes)[0] < bib.SEMELHANCA_MINIMA
    assert bib.melhor_correspondencia("俺", opcoes) == (0.0, None)


def item(titulo, nota=None, id=None, anilist=None):
    return {"titulo": titulo, "nota": nota, "id_anilist": id, "anilist": anilist, "generos": ["Ação"], "descricao": "d"}


def rel(tipo, id):
    return {"edges": [{"relationType": tipo, "node": {"id": id}}]}


def test_remove_lidas_historico_e_franquia():
    itens = [item("Lida", 5, 1, media(1, "Lida", relations=rel("SEQUEL", 2))), item("So no Backup")]
    cands = [media(1, "Lida"), media(2, "Lida 2"), media(3, "Spin", relations=rel("PARENT", 1)),
             media(4, "SO NO BACKUP!"), media(5, "Crossover", relations=rel("CHARACTER", 1)), media(6, "Nova")]
    assert [c["id"] for c in gosto.remover_conhecidas(cands, itens)] == [5, 6]


def test_fontes_repetidas_viram_uma_nota():
    m = media(1, "X")
    obras, y = gosto.com_notas([item("X", 4, 1, m), item("X BR", 0, 1, m), item("Y", 3), item("Z")])
    assert len(obras) == 2 and y.tolist() == [0, 3]
    assert obras[1]["genres"] == ["Action"]


def test_sorteio_sem_repeticao_e_surpresa():
    obras = [{"id": i, "z": z} for i, z in enumerate(np.linspace(-3, 3, 200))]
    rng = np.random.default_rng(0)
    def media_z(s):
        return np.mean([o["z"] for _ in range(100) for o in gosto.sortear(obras, 3, s, rng)])
    assert media_z(0) > 2.4 > media_z(0.5) > media_z(1) + 0.3
    ids = [o["id"] for o in gosto.sortear(obras, 10, 1, rng)]
    assert len(set(ids)) == 10
    assert gosto.sortear([], 3, 0.5) == []


def test_usa_referencia_quando_o_perfil_nao_supera():
    r = {gosto.REFERENCIA: {"gostei_x_catalogo": 0.6, "gostei_x_larguei": 0.6}}
    assert gosto.escolher({**r, gosto.PERFIL: {"gostei_x_catalogo": 0.62, "gostei_x_larguei": 0.6}}) == gosto.REFERENCIA
    assert gosto.escolher({**r, gosto.PERFIL: {"gostei_x_catalogo": 0.8, "gostei_x_larguei": 0.6}}) == gosto.PERFIL


def test_votacao_precisa_superar_o_perfil():
    def r(x):
        return {"gostei_x_catalogo": x, "gostei_x_larguei": 0.6}
    base = {gosto.REFERENCIA: r(0.6), gosto.PERFIL: r(0.8)}
    assert gosto.escolher({**base, gosto.VOTACAO: r(0.82)}) == gosto.PERFIL
    assert gosto.escolher({**base, gosto.VOTACAO: r(0.9)}) == gosto.VOTACAO


def test_leitura_em_comum_aproxima_obras():
    # leitores 0 a 9 leem 1 e 2; 10 a 19 leem 3 e 4; ninguém lê a 5
    reg = np.array([(u, m, 80, 1) for u in range(20) for m in ((1, 2) if u < 10 else (3, 4))])
    c = leitores.Coleitura([1, 2, 3, 4, 5], reg)
    p = c.prever(np.array([0]), [3])
    assert p[1] > p[2] and p[4] == 0
    assert c.mais_lida_com(np.array([0, 2])).tolist()[1:] == [0, -1, 1, -1]


def test_comparacao_aceita_obras_extras_na_coleitura():
    obras = [media(i, "x", genres=["Romance" if i % 2 else "Horror"]) for i in range(60)]
    y = np.array([5.0, 0.0] * 10 + [gosto.CATALOGO] * 40)
    reg = np.array([(u, m, 80, 1) for u in range(30) for m in range(u, u + 30)])
    r = gosto.comparar(obras, y, leitores.Coleitura(range(65), reg), repeticoes=1)
    assert set(r) == {gosto.REFERENCIA, gosto.PERFIL, gosto.VOTACAO}


def test_leitor_vira_linhas_anonimas():
    lista = [{"entries": [{"mediaId": m, "status": "COMPLETED", "score": 70} for m in range(20)]
              + [{"mediaId": 99, "status": "PLANNING", "score": 0}]}]
    linhas = leitores.linhas_do_leitor(3, lista)
    assert len(linhas) == 20 and linhas[0] == (3, 0, 70, 1)
    assert leitores.linhas_do_leitor(3, [{"entries": lista[0]["entries"][:5]}]) == []


def test_perfil_prefere_o_que_foi_bem_avaliado():
    def g(*generos):
        return media(1, "x", genres=list(generos))
    obras = [g("Romance")] * 10 + [g("Horror")] * 10 + [g("Action"), g("Drama")] * 20
    y = np.array([5.0] * 10 + [0.0] * 10 + [gosto.CATALOGO] * 40)
    romance, acao, horror = gosto.Perfil().fit(obras, y).prever([g("Romance"), g("Action"), g("Horror")])
    assert romance > acao > horror


def test_busca_curta_nao_afrouxa_a_semelhanca():
    titulo = "Class de 2 Banme ni Kawaii Onna no Ko"
    assert "class de 2 banme" in bib.buscas_curtas(titulo)
    assert bib.melhor_correspondencia(titulo, [media(1, "Class de Nani")])[0] < bib.SEMELHANCA_MINIMA
