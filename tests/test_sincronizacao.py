"""Troca de dados com o app de leitura. Nenhum teste usa a internet nem os dados reais."""
import json
import os
import sys
import time
from pathlib import Path

import pytest

BACK = Path(__file__).resolve().parents[1] / "pagina" / "backend" / "app"
if not BACK.exists():
    pytest.skip("backend da página não encontrado", allow_module_level=True)
sys.path.insert(0, str(BACK))

import app as servidor  # noqa: E402
from services import servidor_celular  # noqa: E402
from services.analise import biblioteca, gosto, minha_biblioteca, sincronizacao as sinc  # noqa: E402


def do_app(titulo, categorias=(), id=None, na_biblioteca=True, lidos=0):
    return {"titulo": titulo, "categorias": list(categorias), "id_anilist": id, "na_biblioteca": na_biblioteca,
            "capitulos_lidos": lidos}


def anilist(id):
    return {"id": id, "title": {"romaji": f"R{id}", "english": f"E{id}"}, "synonyms": ["Outro", f"R{id}"],
            "countryOfOrigin": "KR", "coverImage": {"medium": "c"}, "description": "d", "genres": [], "tags": []}


@pytest.fixture
def mundo(monkeypatch, tmp_path):
    monkeypatch.setattr(sinc, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(sinc, "RECEBIDO", tmp_path / "recebido.json")
    monkeypatch.setattr(biblioteca, "BIBLIOTECA", tmp_path / "biblioteca.json")
    monkeypatch.setattr(minha_biblioteca, "ARQUIVO", tmp_path / "minha.json")
    monkeypatch.setattr(sinc, "_situacao", {"trabalhando": False, "erro": None})
    monkeypatch.setattr(biblioteca, "ligar", lambda obras, s: [{**o, "anilist": None} for o in obras])
    monkeypatch.setattr(biblioteca, "detalhar", lambda s, ids: {i: anilist(i) for i in ids})
    refeitos = []
    monkeypatch.setattr(gosto, "montar_se_mudou", lambda: refeitos.append(gosto._marca()))
    return refeitos


def esperar():
    limite = time.time() + 5
    while sinc._situacao["trabalhando"]:
        assert time.time() < limite, "o processamento não terminou"
        time.sleep(0.01)


def enviar(*obras, **extra):
    resposta = sinc.receber({"versao": 1, "obras": list(obras), **extra})
    esperar()
    return resposta


def linhas():
    return {o["titulo"]: (o["origem"], o["letra"]) for o in minha_biblioteca.listar()}


def test_obra_da_pagina_vai_ao_app_uma_vez_so(mundo):
    minha_biblioteca.adicionar(7)
    pedido = enviar(do_app("X", ["S"]))["para_adicionar"]
    assert [(p["id_anilist"], p["titulo"], p["titulos"], p["categoria"]) for p in pedido] == [
        (7, "E7", ["R7", "E7", "Outro"], "a ler")]
    # O app adicionou: a mesma resposta já não pede de novo, e a obra passa a ser do Mihon.
    assert enviar(do_app("X", ["S"]), do_app("Nome na fonte", ["a ler"], 7))["para_adicionar"] == []
    assert linhas()["Nome na fonte"] == ("mihon", None)
    # Removida no Mihon: continua na página, mas não volta para o app.
    assert enviar(do_app("X", ["S"]))["para_adicionar"] == []
    assert linhas()["Nome na fonte"] == ("fora_do_mihon", None)


def test_mihon_vence_nas_categorias_e_sumico_preserva_a_nota(mundo):
    enviar(do_app("A", ["S"], 1), do_app("B", ["C"], 2), do_app("Velha", [], 3, False))
    enviar(do_app("A", ["droped hard"], 1))
    assert linhas() == {"A": ("mihon", None), "B": ("fora_do_mihon", "C")}
    obras = {o["titulo"]: o for o in biblioteca.carregar()}
    assert (obras["A"]["nota"], obras["B"]["nota"]) == (0, 2)
    assert not obras["Velha"]["na_biblioteca"]  # o histórico fica, para não virar novidade
    enviar(do_app("A", ["droped hard"], 1), do_app("B", ["A"], 2))  # voltou ao Mihon
    assert linhas()["B"] == ("mihon", "A")


def test_troca_de_fonte_nao_conta_como_sumico(mundo):
    enviar(do_app("Solo: Leveling", ["S"]), do_app("Mesmo nome", ["A"], 1), do_app("Mesmo nome", ["B"], 2))
    enviar(do_app("Solo Leveling", ["S"], 5), do_app("Solo: Leveling", [], None, False), do_app("Mesmo nome", ["A"], 1))
    assert [(o["titulo"], o["origem"]) for o in minha_biblioteca.listar()] == [
        ("Solo Leveling", "mihon"), ("Mesmo nome", "mihon"), ("Mesmo nome", "fora_do_mihon")]


def test_tirar_da_pagina_o_que_saiu_do_mihon(mundo):
    enviar(do_app("A", ["S"]), do_app("B", ["B"], 2))
    enviar(do_app("A", ["S"]))
    c = servidor.app.test_client()

    def mudar(titulo, id, guardar):
        return c.post("/biblioteca/fora_do_mihon", json={"titulo": titulo, "id_anilist": id, "guardar": guardar}).status_code
    assert mudar("A", None, False) == 404  # ainda está no Mihon
    assert mudar("B", 2, False) == 200 and "B" not in linhas()
    enviar(do_app("A", ["A"]))
    assert "B" not in linhas()  # não volta sozinha
    assert mudar("B", 2, True) == 200 and linhas()["B"] == ("fora_do_mihon", "B")
    assert c.post("/biblioteca/fora_do_mihon", json={}).status_code == 400


def test_app_vazio_nao_apaga_as_notas(mundo):
    cheia = [do_app(f"Obra {i}", ["S"], i + 1) for i in range(12)]
    enviar(*cheia)
    for envio in ([], [{**o, "categorias": []} for o in cheia]):
        with pytest.raises(sinc.QuedaSuspeita):
            enviar(*envio)
    assert set(linhas().values()) == {("mihon", "S")}
    enviar(confirmar=True)
    assert set(linhas().values()) == {("fora_do_mihon", "S")}


def test_falha_e_retomada_e_foto_repetida(mundo, monkeypatch):
    boa, chamadas = biblioteca.ligar, []

    def ruim(obras, sessao):
        raise RuntimeError("AniList fora do ar")
    monkeypatch.setattr(biblioteca, "ligar", ruim)
    enviar(do_app("A", ["S"]))
    assert "tenta de novo" in sinc.situacao()["erro"] and linhas() == {}
    monkeypatch.setattr(biblioteca, "ligar", lambda o, s: chamadas.append(1) or boa(o, s))
    sinc.retomar()  # como ao abrir a página
    esperar()
    assert sinc.situacao()["erro"] is None and linhas() == {"A": ("mihon", "S")}
    enviar(do_app("A", ["S"]))
    assert len(chamadas) == 1  # nada mudou: não consulta a AniList de novo


def test_backup_antigo_nao_desfaz_a_sincronizacao(mundo, monkeypatch, tmp_path):
    enviar(do_app("A", ["S"], 1), do_app("B", ["B"], 2))
    arquivo = tmp_path / "app.mihon_2020-01-01_10-00.tachibk"
    arquivo.write_bytes(b"x")
    os.utime(arquivo)  # copiado agora, mas o nome diz que é antigo
    monkeypatch.setattr(biblioteca, "backup_mais_recente", lambda: arquivo)
    monkeypatch.setattr(biblioteca, "ler_backup", lambda a: [{**do_app("A", ["D"], 1), "nota": 1, "descricao": ""}])
    assert biblioteca.atualizar() is False and linhas()["A"] == ("mihon", "S")
    novo = arquivo.rename(tmp_path / "app.mihon_2099-01-01_10-00.tachibk")
    monkeypatch.setattr(biblioteca, "backup_mais_recente", lambda: novo)
    assert biblioteca.atualizar() is True
    assert linhas() == {"A": ("mihon", "D"), "B": ("fora_do_mihon", "B")}


def test_perfil_so_muda_com_o_que_pesa(mundo):
    enviar(do_app("A", ["S"], lidos=1))
    enviar(do_app("A", ["S"], lidos=9))
    enviar(do_app("A", ["B"], lidos=9))
    assert mundo[0] == mundo[1] != mundo[2]


@pytest.mark.parametrize("corpo", [
    None, [], {}, {"versao": 2, "obras": []}, {"versao": 1}, {"versao": 1, "obras": {}},
    *({"versao": 1, "obras": [{**do_app("A"), **ruim}]} for ruim in (
        {"titulo": " "}, {"titulo": 3}, {"categorias": "S"}, {"categorias": [1]}, {"id_anilist": "7"},
        {"id_anilist": True}, {"na_biblioteca": None}, {"capitulos_lidos": -1}))])
def test_dados_invalidos_nao_sao_guardados(mundo, corpo):
    with pytest.raises(ValueError):
        sinc.receber(corpo)
    assert not sinc.RECEBIDO.exists()


def test_porta_do_celular_exige_senha_e_so_sincroniza(mundo):
    senha, c = sinc.ligar(True)["senha"], servidor_celular.criar_app().test_client()

    def com(s):
        return {"Authorization": f"Bearer {s}"}
    for cabecalho in ({}, com(""), com("errada"), {"Authorization": senha}):
        assert c.get("/sincronizar", headers=cabecalho).status_code == 401
        assert c.post("/sincronizar", headers=cabecalho, json={"versao": 1, "obras": []}).status_code == 401
    assert c.get("/sincronizar", headers=com(senha.lower().replace("-", " "))).get_json() == {"versao": 1}
    r = c.post("/sincronizar", headers=com(senha), json={"versao": 1, "obras": [do_app("A", ["S"])]})
    assert r.get_json() == {"versao": 1, "recebidas": 1, "para_adicionar": []}
    esperar()
    assert c.post("/sincronizar", headers=com(senha), json={"versao": 1}).status_code == 400
    for rota in ("/biblioteca", "/sincronizacao", "/console"):
        assert c.get(rota, headers=com(senha)).status_code == 404
    sinc.trocar_senha()
    assert c.get("/sincronizar", headers=com(senha)).status_code == 401


def test_pagina_liga_e_desliga(mundo, monkeypatch):
    aberto = []
    monkeypatch.setattr(servidor_celular, "abrir", lambda: aberto.append(1))
    monkeypatch.setattr(servidor_celular, "fechar", aberto.clear)
    monkeypatch.setattr(servidor_celular, "aberto", lambda: bool(aberto))
    c = servidor.app.test_client()
    assert (c.get("/sincronizacao").get_json()["senha"], aberto) == (None, [])
    r = c.post("/sincronizacao", json={"ligada": True}).get_json()
    assert r["ligada"] and len(r["senha"]) == 19 and aberto and r["erro"] is None
    assert c.post("/sincronizacao/senha", json={}).get_json()["senha"] != r["senha"]
    assert c.post("/sincronizacao/senha").status_code == 400
    assert c.post("/sincronizacao", json={"ligada": "sim"}).status_code == 400
    assert c.post("/sincronizacao", json={"ligada": False}).get_json()["endereco"] is None and not aberto


def test_outros_sites_nao_leem_a_api(mundo):
    c = servidor.app.test_client()

    def liberado(origem):
        return c.get("/sincronizacao", headers={"Origin": origem}).headers.get("Access-Control-Allow-Origin")
    assert liberado("http://localhost:3000") == "http://localhost:3000"
    for origem in ("https://exemplo.test", "http://localhost.exemplo.test:3000", "http://localhost:3000.exemplo.test"):
        assert liberado(origem) is None
    assert c.get("/sincronizacao", headers={"Host": "exemplo.test"}).status_code == 400
