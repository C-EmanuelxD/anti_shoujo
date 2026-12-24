"""Banco da biblioteca: migração dos arquivos antigos, histórico e transações."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

import banco
import biblioteca
import minha_biblioteca


def obra(titulo, nota=None, id=None, tem=True, **k):
    return {"titulo": titulo, "descricao": "d", "generos": ["Ação"], "categorias": ["S"] if nota == 5 else [], "nota": nota,
            "na_biblioteca": tem, "id_anilist": id, "capitulos_lidos": 3, "ligacao": "titulo",
            "anilist": {"id": id, "title": {"romaji": titulo}, "relations": {"edges": []}} if id else None, **k}


@pytest.fixture
def pasta(monkeypatch, tmp_path):
    monkeypatch.setattr(banco, "BANCO", tmp_path / "biblioteca.db")
    return tmp_path


def historico():
    with banco.abrir() as con:
        return [tuple(r) for r in con.execute("SELECT origem, titulo, mudanca, antes, depois FROM historico ORDER BY n")]


def test_migra_os_arquivos_antigos_e_os_guarda(pasta):
    obras = [obra("Á", 5, 1, semelhanca=0.9, mais_parecida="A"), obra("Á", 5, 1), obra("Sem ligação", 0),
             obra("Saiu", 3, 2, fora_do_mihon=True), obra("Velha", None, 3, tem=False)]
    antigos = {"biblioteca.json": {"backup": "3:x", "dados_de": 9.5, "obras": obras},
               "minha_biblioteca.json": [{"id": 8, "title": {}}, {"id": 7, "title": {}}],
               "sincronizacao.json": {"ligada": True, "senha": "S", "ultima": 1.0}}
    for nome, dados in antigos.items():
        (pasta / nome).write_text(json.dumps(dados), encoding="utf-8")
    assert biblioteca.carregar() == obras
    assert [o["id"] for o in minha_biblioteca._ler()] == [8, 7]  # a mais recente continua primeiro
    assert biblioteca.situacao() == {"backup": "3:x", "dados_de": 9.5, "versao": 1}
    with banco.abrir() as con:
        assert banco.ler_estado(con, "senha") == "S"
    assert {a.name for a in pasta.iterdir()} == {"biblioteca.db", "antes_do_sqlite"}
    assert {a.name: json.loads(a.read_text(encoding="utf-8")) for a in (pasta / "antes_do_sqlite").iterdir()} == antigos


def test_arquivo_antigo_quebrado_nao_deixa_banco_pela_metade(pasta):
    (pasta / "biblioteca.json").write_text(json.dumps({"backup": "x", "obras": [{"titulo": "falta tudo"}]}), encoding="utf-8")
    for _ in range(2):
        with pytest.raises(KeyError):
            biblioteca.carregar()
    assert (pasta / "biblioteca.json").exists()
    with sqlite3.connect(pasta / "biblioteca.db") as con:
        assert con.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0


def test_banco_novo_comeca_vazio(pasta):
    with pytest.raises(FileNotFoundError):
        biblioteca.carregar()
    assert minha_biblioteca.listar() == [] and minha_biblioteca.situacoes() == {}


def test_obras_repetidas_nao_dividem_os_mesmos_dados(pasta):
    biblioteca.gravar([obra("A", 5, 1), obra("A", 5, 1)], "m")
    a, b = biblioteca.carregar()
    a["anilist"]["id"] = 99  # o sorteio altera estes dados
    assert b["anilist"]["id"] == 1


def test_historico_anota_so_o_que_mudou(pasta):
    biblioteca.gravar([obra("A", 5, 1), obra("A", 3, 1), obra("B", None, 2), obra("Nova ligação", 4)], "1", 1.0, "app")
    assert historico() == []  # a primeira carga não é mudança
    biblioteca.gravar([obra("A", 5, 1), obra("Nova ligação", 4, 9), obra("C", 0, 3)], "2", 2.0, "app")
    assert historico() == [("app", "C", "entrou", None, None), ("app", "C", "nota", None, 0), ("app", "B", "saiu", None, None)]
    biblioteca.gravar([obra("A", 0, 1), obra("Nova ligação", 4, 9), obra("C", 0, 3)], "3", 3.0, "app")
    assert historico()[3:] == [("app", "A", "nota", 5, 0)]


def test_erro_no_meio_desfaz_tudo(pasta):
    biblioteca.gravar([obra("A", 5, 1)], "1")
    with pytest.raises(KeyError):
        biblioteca.gravar([obra("B", 5, 2), {"titulo": "incompleta"}], "2")
    assert [o["titulo"] for o in biblioteca.carregar()] == ["A"] and biblioteca.situacao()["backup"] == "1"


def test_gravacoes_ao_mesmo_tempo(pasta, monkeypatch):
    monkeypatch.setattr(biblioteca, "detalhar", lambda s, ids: {i: {"id": i, "title": {}} for i in ids})
    with ThreadPoolExecutor(8) as fila:  # a primeira delas também cria o banco
        assert all(fila.map(minha_biblioteca.adicionar, [*range(1, 25), *range(1, 25)]))
    assert sorted(o["id"] for o in minha_biblioteca._ler()) == list(range(1, 25))


def test_detalhes_sem_uso_sao_limpos(pasta, monkeypatch):
    monkeypatch.setattr(biblioteca, "detalhar", lambda s, ids: {i: {"id": i, "title": {}} for i in ids})
    minha_biblioteca.adicionar(7)
    biblioteca.gravar([obra("A", 5, 1)], "1")
    biblioteca.gravar([obra("B", 5, 2)], "2")
    with banco.abrir() as con:
        assert [r[0] for r in con.execute("SELECT id FROM anilist ORDER BY id")] == [2, 7]
