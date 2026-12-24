"""Insight com AniList e Gemini simulados."""
import pytest

import gemini
import insight


def obra(**outros):
    tags = [{"name": "School", "rank": 90}, {"name": "Tragedy", "rank": 80, "isMediaSpoiler": True}, {"name": "Maids", "rank": 20}]
    return {"id": 1, "title": {"romaji": "R", "english": None}, "genres": ["Romance"], "description": "Uma história.",
            "status": "FINISHED", "chapters": 10, "siteUrl": "u", "tags": tags, "reviews": {"nodes": []},
            "stats": {"statusDistribution": [{"status": "PLANNING", "amount": 900}, {"status": "CURRENT", "amount": 90},
                                             {"status": "DROPPED", "amount": 10}]}, **outros}


def resposta(**outros):
    return {"como_e": "c", "para_quem": "p", "atencao": ["a", " "], **outros}


@pytest.fixture
def pedidos(monkeypatch):
    feitos = []

    def perguntar(instrucao, conteudo, esquema, **k):
        feitos.append((instrucao, conteudo, esquema))
        return resposta(elogios=[{"ponto": "arte", "resenhas": [1, 1, 9]}, {"ponto": "inventado", "resenhas": [7]}], criticas=[])
    monkeypatch.setattr(gemini, "perguntar", perguntar)
    return feitos


def test_sem_resenha_nao_ha_opiniao(pedidos):
    r = insight.escrever(obra())
    instrucao, conteudo, esquema = pedidos[0]
    assert "elogios" not in esquema["properties"] and "elogios" not in instrucao
    assert r["resenhas"] == 0 and r["atencao"] == ["a"]
    assert "Tragedy" not in conteudo and "Maids" not in conteudo  # spoiler e tag fraca ficam fora


def test_ponto_sem_resenha_existente_e_descartado(pedidos):
    nos = [{"score": 80, "summary": "", "body": "bom " * 40 + "~!ele morre!~ img(http://x)"}, {"score": 50, "body": "curta"}]
    r = insight.escrever(obra(reviews={"nodes": nos}))
    assert r["resenhas"] == 1 and r["elogios"] == [{"ponto": "arte", "quantas": 1}]
    assert "ele morre" not in pedidos[0][1] and "http" not in pedidos[0][1]


def test_gemini_fora_do_ar_mantem_o_resto(monkeypatch):
    def falhar(*a, **k):
        raise gemini.ErroGemini("x")
    monkeypatch.setattr(gemini, "perguntar", falhar)
    monkeypatch.setattr(insight, "buscar", lambda i: obra())
    monkeypatch.setattr(insight, "historico", lambda o: {"favor": [], "contra": []})
    r = insight.montar(1)
    assert r["ia"] is None and r["numeros"] == {"leitores": 100, "largaram": 0.1, "comum": 0.05}
    monkeypatch.setattr(insight, "buscar", lambda i: None)
    assert insight.montar(1) is None


def test_sem_biblioteca_o_historico_fica_vazio(monkeypatch, tmp_path):
    monkeypatch.setattr(insight.biblioteca.banco, "BANCO", tmp_path / "biblioteca.db")
    assert insight.historico(obra()) == {"favor": [], "contra": []}


def test_poucos_leitores_nao_viram_porcentagem():
    assert insight.numeros(obra(stats={"statusDistribution": [{"status": "DROPPED", "amount": 3}]})) is None


def test_historico_compara_amadas_e_largadas():
    def item(i, nota, tags):
        a = {"id": i, "genres": ["Romance"], "tags": [{"name": t, "rank": 90} for t in tags], "title": {"romaji": str(i)}}
        return {"titulo": str(i), "id_anilist": i, "anilist": a, "nota": nota, "categorias": []}
    itens = [item(10 + n, 5, ["School"]) for n in range(5)] + [item(30 + n, 0, ["Gore"]) for n in range(6)]
    itens += [item(50 + n, 3, ["School", "Gore"]) for n in range(5)]  # notas do meio não contam
    alvo = obra(tags=[{"name": "School", "rank": 90}, {"name": "Gore", "rank": 90}])
    assert insight.historico(alvo, itens) == {
        "favor": [{"tema": "School", "amou": 5, "largou": 0}], "contra": [{"tema": "Gore", "amou": 0, "largou": 6}]}
