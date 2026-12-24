import json

import numpy as np
import pytest
import requests

import monta_dataset as md
import pre_proc as pp

HISTORIA = "A shy girl moves to a new town and slowly falls in love with the quiet boy who lives next door."


def obra(id, tags, descricao=HISTORIA, relacoes=(), titulo=None, generos=("Romance",)):
    return {"id": id, "title": {"romaji": titulo or f"Obra {id}", "english": None},
            "description": descricao, "genres": list(generos),
            "tags": [{"name": n, "rank": r} for n, r in tags], "countryOfOrigin": "JP", "format": "MANGA",
            "relations": {"edges": [{"relationType": t, "node": {"id": i}} for t, i in relacoes]}}


def test_limpeza_remove_creditos_notas_html_e_rotulos():
    bruto = HISTORIA + "<br><br>\n(Source: VIZ Media)\n<i>Notes: Includes four extra chapters.</i>"
    assert pp.limpar_texto(bruto) == HISTORIA
    assert pp.limpar_texto("It&rsquo;s a shoujo &amp; josei story") == "It’s a & story"
    assert "http" not in pp.limpar_texto(HISTORIA + "\n---\n**Links:** [Raw](https://x.com)")
    assert pp.limpar_texto(None) == ""


def test_nota_no_inicio_nao_apaga_a_sinopse():
    assert HISTORIA in pp.limpar_texto("Note: " + HISTORIA)


def test_rotulos():
    assert pp.rotulo_publico(["Shoujo"]) == 1 == pp.rotulo_publico(["Josei"])
    assert pp.rotulo_publico(["Seinen"]) == 0
    assert pp.rotulo_publico(["Shoujo", "Seinen"]) is None
    assert pp.rotulo_publico([]) is None
    f, m = {"name": "Female Protagonist", "rank": 90}, {"name": "Male Protagonist", "rank": 80}
    assert (pp.rotulo_protagonista([f]), pp.rotulo_protagonista([m]), pp.rotulo_protagonista([f, m])) == (1, 0, None)


def test_protagonista_feminina_nao_define_publico():
    linha, = pp.montar([obra(1, [("Seinen", 90), ("Female Protagonist", 95)])], [])
    assert (linha["publico_feminino"], linha["protagonista_feminina"]) == (0, 1)


def test_bl_gl_e_sem_demografia_ficam_fora():
    obras = [obra(1, [("Shoujo", 90), ("Boys' Love", 90)], HISTORIA + " a"),
             obra(2, [("Seinen", 90), ("Yuri", 90)], HISTORIA + " b"),
             obra(3, [("Villainess", 90)], HISTORIA + " c")]
    pt = [{"id": "x", "id_anilist": 1, "titulo": "T", "descricao": HISTORIA, "demografia": "shoujo", "tags": [], "pais": "ja"}]
    assert pp.montar(obras, pt) == []


def test_tag_yuri_secundaria_nao_exclui_romance_hetero():
    assert len(pp.montar([obra(1, [("Shounen", 90), ("Yuri", 40)])], [])) == 1


def test_franquia_e_traducao_ficam_no_mesmo_grupo():
    obras = [obra(1, [("Shoujo", 90)], HISTORIA + " um"),
             obra(2, [("Shoujo", 90)], HISTORIA + " dois", [("SEQUEL", 1)]),
             obra(3, [("Shoujo", 90)], HISTORIA + " tres", [("CHARACTER", 1)])]
    pt = [{"id": "x", "id_anilist": 2, "titulo": "T", "descricao": HISTORIA + " pt", "demografia": "shoujo", "tags": [], "pais": "ja"}]
    g = {l["chave"]: l["grupo"] for l in pp.montar(obras, pt)}
    assert g["al1"] == g["al2"] == g["mdx"] != g["al3"]


def da_base(uuid, demografia, sinopse, anilist=None, **outros):
    return {"ids": {"mangadex": uuid, "anilist": anilist}, "titulo": f"Base {uuid}", "titulos_alternativos": [],
            "sinopse": sinopse, "idioma_sinopse": "en", "generos": ["Romance"], "temas": [], "demografia": demografia,
            "tipo": "manhwa", "classificacao": "safe", **outros}


def test_base_externa_entra_com_os_mesmos_criterios():
    obras = [obra(1, [("Shoujo", 90)], HISTORIA), obra(2, [("Josei", 90), ("Yaoi", 90)], HISTORIA + " bl")]
    base = [da_base("a", ["seinen"], HISTORIA + " a", anilist="1"),  # mesma obra: mesmo grupo
            da_base("b", ["josei"], HISTORIA + " b", idioma_sinopse="pt-br"),
            da_base("c", ["josei"], HISTORIA),  # sinopse repetida
            da_base("d", ["josei"], HISTORIA + " d", anilist="2"),  # BL segundo a AniList
            da_base("e", ["josei"], HISTORIA + " e", temas=["Girls' Love"]),
            da_base("f", ["seinen"], HISTORIA + " f", generos=["Action"]),
            da_base("g", ["seinen"], HISTORIA + " g", classificacao="erotica"),
            da_base("h", [], HISTORIA + " h"), da_base("i", ["seinen"], HISTORIA + " i", idioma_sinopse="fr")]
    linhas = {l["chave"]: l for l in pp.montar(obras, [], base)}
    assert set(linhas) == {"al1", "mda", "mdb"}
    assert linhas["mda"]["grupo"] == linhas["al1"]["grupo"] != linhas["mdb"]["grupo"]
    assert (linhas["mda"]["publico_feminino"], linhas["mda"]["pais"], linhas["mdb"]["idioma"]) == (0, "KR", "pt")


def test_base_ausente_nao_quebra(tmp_path):
    assert list(pp.linhas_da_base(tmp_path / "nada.jsonl")) == []


class Resposta:
    def __init__(self, status=200, dados=None):
        self.status_code, self._d, self.headers = status, dados or {}, {"Retry-After": "0"}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return self._d


def test_falha_definitiva_gera_erro_e_nao_fim_da_lista():
    with pytest.raises(md.ErroColeta):
        md.requisitar(lambda: Resposta(500), tentativas=3, dormir=lambda s: None)


def test_limite_de_requisicoes_tenta_de_novo():
    fila = [Resposta(429), Resposta(200, {"ok": 1})]
    assert md.requisitar(lambda: fila.pop(0), dormir=lambda s: None) == {"ok": 1}


def test_cache_retoma_sem_buscar(tmp_path, monkeypatch):
    monkeypatch.setattr(md, "PASTA_CACHE", tmp_path)
    assert md.com_cache("p", lambda: {"a": 1}) == ({"a": 1}, False)
    assert md.com_cache("p", lambda: pytest.fail("não devia buscar")) == ({"a": 1}, True)
    assert json.loads((tmp_path / "p.json").read_text()) == {"a": 1}


def test_parar_no_meio_nao_estraga_o_arquivo(tmp_path):
    arquivo = tmp_path / "a.json"
    arquivo.write_text("inteiro", encoding="utf-8")
    with pytest.raises(KeyboardInterrupt), md.gravacao_segura(arquivo) as tmp:
        tmp.write_text("met", encoding="utf-8")
        raise KeyboardInterrupt
    assert arquivo.read_text(encoding="utf-8") == "inteiro" and list(tmp_path.iterdir()) == [arquivo]


def test_cache_de_embeddings_cresce_sem_recalcular(tmp_path, monkeypatch):
    import modelo
    pedidos = []

    def gerar(textos):
        pedidos.extend(textos)
        return np.array([[len(t), 1.0] for t in textos])
    monkeypatch.setattr(modelo, "CACHE_EMBEDDINGS", tmp_path / "cache" / "e.npz")
    monkeypatch.setattr(modelo, "gerar_embeddings", gerar)
    modelo.embeddings_com_cache(["a", "bb"])
    assert modelo.embeddings_com_cache(["ccc", "a"]).tolist() == [[3, 1], [1, 1]]
    assert pedidos == ["a", "bb", "ccc"] and len(list((tmp_path / "cache").iterdir())) == 1


def test_base_liga_titulos_que_a_anilist_nao_acha(tmp_path):
    import biblioteca

    def b(i, titulo, outros=(), sinopse="x"):
        return {"ids": {"anilist": i}, "titulo": titulo, "titulos_alternativos": list(outros), "sinopse": sinopse}
    linhas = [b(1, "The World After the Fall", ["O Mundo após a Queda"]), b(None, "God Game"),
              b(2, "Douka Ore wo Houtteoitekure: Naze ka Bocchi"),
              b(3, "Lucky Star", sinopse="four school girls talking about anime"), b(4, "Lucky Star", sinopse="space pirate hunting treasure")]
    (tmp_path / "mangadex.jsonl").write_text("\n".join(map(json.dumps, linhas)), encoding="utf-8")
    obras = [{"titulo": t, "id_anilist": i, "descricao": d, "ligacao": "nenhuma"} for t, i, d in [
        ("O Mundo após a Queda", None, ""), ("God Game", None, ""), ("Dou ka Ore wo Houtte Oitekure", None, ""),
        ("Lucky Star", None, "A space pirate looks for treasure"), ("The World After the Fall", 9, "")]]
    assert biblioteca.ligar_pela_base(obras, tmp_path) == 3
    assert [o["id_anilist"] for o in obras] == [1, None, 2, 4, 9]
