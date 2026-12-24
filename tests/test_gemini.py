"""Gemini simulado: nenhum teste usa a internet nem a chave real."""
import json

import pytest

import gemini
import leitura_gemini as lg


class Resposta:
    def __init__(self, status=200, corpo=None):
        self.status_code, self.ok, self._c = status, status == 200, corpo or {}

    def json(self):
        return self._c


def certo(dados):
    return Resposta(200, {"candidates": [{"content": {"parts": [{"text": json.dumps(dados)}]}}]})


def cota(quota):
    return Resposta(429, {"error": {"details": [{"violations": [{"quotaId": quota}]}]}})


@pytest.fixture
def rede(monkeypatch, tmp_path):
    fila, pedidos = [], []

    def post(url, json, timeout, headers):
        pedidos.append((url, json, headers))
        return fila.pop(0)
    monkeypatch.setattr(gemini.requests, "post", post)
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    monkeypatch.setattr(gemini, "chave", lambda: "segredo")
    monkeypatch.setattr(gemini, "CACHE", tmp_path)
    return fila, pedidos


def test_cache_novas_tentativas_e_chave_fora_do_endereco(rede):
    fila, pedidos = rede
    fila += [Resposta(503), certo([1])]
    assert gemini.perguntar("i", "c", {}) == [1] == gemini.perguntar("i", "c", {})  # a segunda vem do cache
    assert len(pedidos) == 2
    assert all("segredo" not in url and h["x-goog-api-key"] == "segredo" for url, _, h in pedidos)


def test_cache_cortado_pergunta_de_novo(rede, tmp_path):
    rede[0].extend([certo([1]), certo([2])])
    gemini.perguntar("i", "c", {})
    guardado, = tmp_path.iterdir()  # nenhum temporário fica para trás
    guardado.write_text("[1", encoding="utf-8")
    assert gemini.perguntar("i", "c", {}) == [2] == gemini.perguntar("i", "c", {})


def test_cota_do_dia_nao_insiste_e_a_do_minuto_sim(rede):
    fila, pedidos = rede
    fila.append(cota("GenerateRequestsPerDayPerProjectPerModel-FreeTier"))
    with pytest.raises(gemini.CotaEsgotada):
        gemini.perguntar("i", "a", {})
    assert len(pedidos) == 1
    fila += [cota("GenerateRequestsPerMinutePerProjectPerModel-FreeTier"), certo([2])]
    assert gemini.perguntar("i", "b", {}) == [2]


def test_erro_nunca_mostra_a_chave(rede):
    rede[0].append(Resposta(400))
    with pytest.raises(gemini.ErroGemini) as e:
        gemini.perguntar("i", "c", {})
    assert "segredo" not in str(e.value)


def analise(p):
    return {"prob_publico_feminino": p, "veredito": "incerto", "limites": [0.3, 0.7]}


def test_reforcar_junta_e_segue_sem_resposta(monkeypatch, tmp_path):
    arquivo = tmp_path / "g.json"
    arquivo.write_text(json.dumps({m: {"base": 0, "texto": 1, "gemini": 1, "limites": [0.35, 0.65]} for m in lg.MODELOS}), encoding="utf-8")
    monkeypatch.setattr(lg, "ARQUIVO", arquivo)
    monkeypatch.setattr(gemini, "chave", lambda: "segredo")
    lidos = []

    def ler(textos, modelo, **k):
        lidos.append((modelo, textos))
        return [{"prob": 0.05, "motivo": "m", "protagonista": "feminina"} if t == "a" else None for t in textos]
    monkeypatch.setattr(lg, "ler", ler)
    r = lg.reforcar(["a", "curto", "b"], [analise(0.5), analise(None), analise(0.9)])
    # Texto curto demais nem é enviado; o segundo modelo só recebe o que faltou.
    assert lidos == [(lg.MODELOS[0], ["a", "b"]), *((m, ["b"]) for m in lg.MODELOS[1:])]
    assert r[0]["veredito"] == "masculino" and r[0]["prob_publico_feminino"] == 0.05 and r[0]["limites"] == [0.35, 0.65]
    assert r[2] == analise(0.9)


def test_ler_descarta_ids_e_notas_invalidas(monkeypatch):
    monkeypatch.setattr(gemini, "perguntar", lambda *a, **k: [
        {"id": 0, "prob_mulheres": 80, "motivo": " x ", "protagonista": "feminina"},
        {"id": 7, "prob_mulheres": 10, "motivo": "", "protagonista": "feminina"},
        {"id": 1, "prob_mulheres": 400, "motivo": "", "protagonista": "feminina"}])
    assert lg.ler(["a", "b"]) == [{"prob": 0.8, "motivo": "x", "protagonista": "feminina"}, None]
