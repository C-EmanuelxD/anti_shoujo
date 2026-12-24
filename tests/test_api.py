"""Rotas da página com AniList e modelo simulados."""
import sys
from pathlib import Path

import pytest

BACK = Path(__file__).resolve().parents[1] / "pagina" / "backend" / "app"
if not BACK.exists():
    pytest.skip("backend da página não encontrado", allow_module_level=True)
sys.path.insert(0, str(BACK))

import app as servidor  # noqa: E402
import routes.obter_obras as rotas  # noqa: E402
import services.analise as analise  # noqa: E402


def media(id, tags, generos=("Romance",)):
    return {"id": id, "title": {"romaji": f"Obra {id}"}, "description": "texto", "chapters": None, "meanScore": 80,
            "siteUrl": "u", "coverImage": {"medium": "i"}, "genres": list(generos),
            "tags": [{"name": n, "rank": 90} for n in tags]}


OBRAS = {
    "homem": {**media(1, ["Seinen", "Female Protagonist"]), "countryOfOrigin": "KR"},
    "mulher": media(2, ["Josei"]),
    "manhwa": media(3, ["Harem"]),
    "acao": media(4, [], ["Action"]),
}


@pytest.fixture
def cliente(monkeypatch, tmp_path):
    def buscar(nome):
        if nome == "quebra":
            raise RuntimeError("fora do ar")
        return (OBRAS[nome], 200) if nome in OBRAS else ({}, 404)

    monkeypatch.setattr(rotas, "obra_request", buscar)
    monkeypatch.setattr(analise.veredito, "classificar_varios", lambda ts: [
        {"prob_publico_feminino": 0.9, "prob_protagonista_feminina": 0.9, "veredito": "feminino", "aviso": None}
        for _ in ts])
    monkeypatch.setattr(analise.veredito.publico, "carregar", lambda: {"demografia": {}, "leitores": {}, "limites": None})
    monkeypatch.setattr(analise.veredito, "limites_incerto", lambda: [0.3, 0.7])
    monkeypatch.setattr(analise.veredito.leitura_gemini, "disponivel", lambda: False)  # testes nunca usam a internet
    monkeypatch.setattr(analise.biblioteca.banco, "BANCO", tmp_path / "biblioteca.db")
    monkeypatch.setattr(analise.minha_biblioteca, "_do_mihon", lambda: [
        {"titulo": "Do Mihon", "id_anilist": 900, "categorias": ["droped hard", "B"], "na_biblioteca": True,
         "capitulos_lidos": 7, "anilist": None, "descricao": "d"}])
    monkeypatch.setattr(analise.biblioteca, "detalhar", lambda s, ids: {
        i: {**media(i, []), "title": {"romaji": "R", "english": "Star"}, "countryOfOrigin": "KR"} for i in ids if i < 1000})
    return servidor.app.test_client()


def test_demografia_oficial_vence_e_protagonista_nao_reprova(cliente):
    r = cliente.get("/obras", query_string={"nomes": "homem\nmulher\n\n manhwa \nacao"}).get_json()["obras"]
    assert [(o["veredito"], o["origem_veredito"]) for o in r] == [
        ("masculino", "demografia oficial"), ("feminino", "demografia oficial"),
        ("feminino", "texto"), ("feminino", "texto")]
    assert r[0]["protagonista_tag"] == "feminina" and r[0]["tags_filtradas"] == []
    assert r[2]["tags_filtradas"] == ["Harem"]
    assert (r[0]["pais"], r[0]["generos"]) == ("KR", ["Romance"])
    assert (r[1]["pais"], r[3]["generos"]) == (None, ["Action"])  # sem país, a página só não mostra o tipo
    assert [o["reprovada"] for o in r] == [False, True, True, False]  # fora do romance, a sinopse não basta
    assert "Não é romance" in r[3]["aviso"] and r[0]["aviso"] is None


def test_ordem_das_fontes_do_veredito(cliente, sorteio, monkeypatch):
    monkeypatch.setattr(analise.veredito.publico, "carregar", lambda: {
        "demografia": {3: ["Seinen"], 2: ["Shounen"]}, "leitores": {1: 0.99, 3: 0.99, 4: 0.05}, "limites": [0.2, 0.8]})
    r = cliente.get("/obras", query_string={"nomes": "homem\nmulher\nmanhwa\nacao"}).get_json()["obras"]
    assert [(o["veredito"], o["origem_veredito"], o["demografia"]) for o in r] == [
        ("masculino", "demografia oficial", ["Seinen"]), ("feminino", "demografia oficial", ["Josei"]),
        ("masculino", "demografia oficial", ["Seinen"]), ("masculino", "leitores", [])]
    # Quem lê vale fora do romance: sem aviso e com os limites próprios.
    assert (r[2]["prob_leitores"], r[2]["limites"], r[1]["limites"]) == (0.99, [0.2, 0.8], [0.3, 0.7])
    assert (r[3]["aviso"], r[3]["limites"], r[3]["prob_leitores"]) == (None, [0.2, 0.8], 0.05)


def test_sortear_oculta_por_quem_le_fora_do_romance(sorteio, monkeypatch):
    monkeypatch.setattr(analise.veredito.publico, "carregar", lambda: {
        "demografia": {}, "leitores": {2: 0.1, 3: 0.95}, "limites": [0.2, 0.8]})
    assert {o["id"] for o in sorteio().get_json()["obras"]} == {1, 2}


def test_gemini_so_le_obras_que_dependem_da_sinopse(cliente, monkeypatch):
    pedidos = []

    def reforcar(textos, analises):
        pedidos.append(len(textos))
        for a in analises:
            a.update(prob_publico_feminino=0.1, veredito="masculino", limites=[0.4, 0.6], motivo_gemini="m")
        return analises
    monkeypatch.setattr(analise.veredito.leitura_gemini, "reforcar", reforcar)
    monkeypatch.setattr(analise.veredito.publico, "carregar", lambda: {
        "demografia": {}, "leitores": {4: 0.9}, "limites": [0.2, 0.8]})
    r = cliente.get("/obras", query_string={"nomes": "homem\nmulher\nmanhwa\nacao"}).get_json()["obras"]
    assert pedidos == [1]  # só o manhwa: os outros têm demografia ou leitores
    assert (r[2]["veredito"], r[2]["limites"], r[2]["motivo_gemini"]) == ("masculino", [0.4, 0.6], "m")
    assert cliente.post("/classificar", json={"texto": "oi"}).get_json()["veredito"] == "masculino"


def test_insight(cliente, monkeypatch):
    respostas = {1: {"ia": None}, 2: None}
    monkeypatch.setattr(analise.insight, "montar", lambda i: respostas[i])
    assert cliente.get("/insight/1").get_json() == {"ia": None}
    assert (cliente.get("/insight/2").status_code, cliente.get("/insight/3").status_code) == (404, 502)
    assert cliente.get("/insight/x").status_code == 404


def test_nao_encontradas_e_falhas_sao_separadas(cliente):
    r = cliente.get("/obras", query_string={"nomes": "nada\nquebra\nhomem"}).get_json()
    assert (r["nao_encontradas"], r["falhas"], len(r["obras"])) == (["nada"], ["quebra"], 1)


def test_faixa_incerta_vai_nas_respostas(cliente, sorteio):
    assert cliente.post("/classificar", json={"texto": "oi"}).get_json()["limites"] == [0.3, 0.7]
    assert cliente.get("/obras", query_string={"nomes": "homem"}).get_json()["obras"][0]["limites"] == [0.3, 0.7]
    assert sorteio().get_json()["obras"][0]["limites"] == [0.3, 0.7]


def test_limites_de_entrada(cliente):
    assert cliente.get("/obras").get_json()["obras"] == []
    assert cliente.get("/obras", query_string={"nomes": "\n".join(map(str, range(51)))}).status_code == 400
    for corpo in ({}, {"texto": "  "}, {"texto": 3}, {"texto": "a" * 20001}, []):
        assert cliente.post("/classificar", json=corpo).status_code == 400
    assert cliente.post("/classificar", json={"texto": "oi"}).status_code == 200


@pytest.fixture
def sorteio(monkeypatch, cliente):
    import routes.sorteio as rota

    def bruta(id, tags, veredito, generos=("Romance",)):
        return {**media(id, tags, generos), "z": 0, "countryOfOrigin": "KR",
                "title": {"romaji": "Byeol", "english": "Star"}, "afinidade": 50, "motivo": {"pontos_fortes": [], "parecida_com": "X"},
                "previsao": {"prob_publico_feminino": 0.5, "prob_protagonista_feminina": 0.5, "veredito": veredito, "aviso": None}}

    dados = {"criterio": "tags", "a_ler": [], "novas": [
        bruta(1, ["Seinen"], "feminino"), bruta(2, [], "feminino"),
        bruta(3, [], "feminino", ["Action"]), bruta(4, ["Harem"], "masculino")]}
    monkeypatch.setattr(rota, "carregar_sorteio", lambda: dados)
    monkeypatch.setattr(rota, "montar_se_mudou", lambda: None)
    return lambda **p: cliente.get("/sortear", query_string={"quantidade": 10, **p})


def test_sortear_filtros(sorteio):
    def ids(**p):
        return {o["id"] for o in sorteio(**p).get_json()["obras"]}
    # 1: demografia oficial vence; 3: fora do romance o veredito não oculta.
    assert ids() == {1, 3}
    assert sorteio().get_json()["obras"][0]["nome"] == "Star"
    assert ids(ocultar_femininas=0, filtrar_tags=0) == {1, 2, 3, 4}
    assert ids(genero="Action") == {3}
    r = sorteio(excluir="1,3").get_json()
    assert (r["obras"], r["restantes"], r["total"]) == ([], 0, 2)
    assert ids() == {1, 3}  # as previsões guardadas não são alteradas


def test_sortear_por_tipo(sorteio):
    assert sorteio(tipo="manhwa").get_json()["total"] == 2  # as obras simuladas são coreanas
    assert sorteio(tipo="manga").get_json()["total"] == 0


def test_sortear_entradas(sorteio):
    assert sorteio(modo="a_ler").get_json()["total"] == 0
    for ruim in ({"modo": "x"}, {"tipo": "x"}, {"surpresa": "abc"}, {"excluir": "1,a"}):
        assert sorteio(**ruim).status_code == 400


def test_biblioteca_adiciona_lista_e_remove(cliente, sorteio):
    assert cliente.post("/biblioteca", json={"id": 1}).get_json() == {"biblioteca": "pagina"}
    cliente.post("/biblioteca", json={"id": 1})  # repetir não duplica
    nova, mihon = cliente.get("/biblioteca").get_json()["obras"]
    assert (nova["nome"], nova["estado"], nova["origem"]) == ("Star", "ler", "pagina")
    assert (mihon["nome"], mihon["estado"], mihon["letra"], mihon["capitulos_lidos"]) == ("Do Mihon", "dropados", "B", 7)
    # deixa de ser sugerida como nova e aparece marcada na busca
    assert {o["id"] for o in sorteio().get_json()["obras"]} == {3}
    assert cliente.get("/obras", query_string={"nomes": "homem"}).get_json()["obras"][0]["biblioteca"] == "pagina"
    assert cliente.delete("/biblioteca/1").status_code == 200
    assert {o["id"] for o in sorteio().get_json()["obras"]} == {1, 3}


def test_biblioteca_entradas_invalidas(cliente):
    for corpo in ({}, {"id": "1"}, {"id": True}, {"id": -1}, []):
        assert cliente.post("/biblioteca", json=corpo).status_code == 400
    assert cliente.post("/biblioteca", json={"id": 5000}).status_code == 404
    assert cliente.post("/biblioteca", json={"id": 900}).get_json() == {"biblioteca": "mihon"}
    assert cliente.delete("/biblioteca/900").status_code == 404  # as do Mihon não são removidas aqui


def test_estado_das_categorias():
    e = analise.minha_biblioteca.estado
    assert [e(c) for c in (["droped hard", "lido"], ["A", "semanal"], ["a ler"], ["S"], ["B", "lido"])] == [
        "dropados", "lendo", "ler", "lidos", "lidos"]
