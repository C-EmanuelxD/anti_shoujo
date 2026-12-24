"""Recebe a biblioteca do app de leitura (fork do Mihon) e devolve o que falta nele.

O app envia uma foto completa da biblioteca. Ela é guardada na hora e processada
em segundo plano, porque ligar títulos novos à AniList pode levar minutos. Se
algo falhar, a mesma foto é processada de novo na próxima vez.

Só obras, categorias e progresso entram aqui. Campos desconhecidos são ignorados.
"""
import hashlib
import hmac
import json
import secrets
import threading
import time

import requests

import biblioteca
import gosto
import minha_biblioteca
from mihon import CATEGORIA_A_LER, nota_das_categorias
from monta_dataset import PASTA_DADOS

CONFIG = PASTA_DADOS / "sincronizacao.json"
RECEBIDO = PASTA_DADOS / "mihon_recebido.json"
VERSAO = 1  # aumente se o formato trocado com o app mudar
MAX_OBRAS = 20000
MAX_SINOPSE = 20000
QUEDA_SUSPEITA = 0.5  # perder mais que isto de uma vez parece erro do app
LETRAS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sem letras e números que se confundem

_trava = threading.Lock()
_situacao = {"trabalhando": False, "erro": None}


class QuedaSuspeita(Exception):
    """A foto recebida perdeu obras ou notas demais em relação à anterior."""


def _ler(arquivo, padrao):
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else padrao


def _gravar(arquivo, dados):
    tmp = arquivo.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    tmp.replace(arquivo)


# --- Conexão -----------------------------------------------------------------

def config():
    return {"ligada": False, "senha": None, "ultima": None, **_ler(CONFIG, {})}


def _mudar_config(**novos):
    dados = {**config(), **novos}
    _gravar(CONFIG, dados)
    return dados


def nova_senha():
    sorteada = "".join(secrets.choice(LETRAS) for _ in range(16))
    return "-".join(sorteada[i:i + 4] for i in range(0, 16, 4))


def ligar(ligada):
    with _trava:
        return _mudar_config(ligada=ligada, senha=config()["senha"] or nova_senha())


def trocar_senha():
    with _trava:
        return _mudar_config(senha=nova_senha())


def senha_confere(recebida):
    def limpa(s):
        return "".join(c for c in (s or "").upper() if c.isalnum()).encode()
    certa = config()["senha"]
    return bool(certa) and hmac.compare_digest(limpa(recebida), limpa(certa))


# --- Recebimento -------------------------------------------------------------

def _textos(valor):
    return isinstance(valor, list) and all(isinstance(v, str) for v in valor)


def _item(o):
    """Uma obra do app no mesmo formato das obras do backup."""
    if not isinstance(o, dict) or not isinstance(o.get("titulo"), str) or not o["titulo"].strip():
        raise ValueError("Há uma obra sem título.")
    titulo, erro = o["titulo"].strip(), f"Dados inválidos em {o['titulo'].strip()[:60]!r}: "
    categorias, generos = o.get("categorias"), o.get("generos") or []
    id_anilist, lidos = o.get("id_anilist"), o.get("capitulos_lidos", 0)
    if not _textos(categorias) or not _textos(generos):
        raise ValueError(erro + "categorias e gêneros devem ser listas de textos.")
    if type(o.get("na_biblioteca")) is not bool:
        raise ValueError(erro + "falta dizer se está na biblioteca.")
    if id_anilist is not None and (type(id_anilist) is not int or id_anilist <= 0):
        raise ValueError(erro + "id da AniList.")
    if type(lidos) is not int or lidos < 0:
        raise ValueError(erro + "capítulos lidos.")
    categorias = [c.strip() for c in categorias]
    return {"titulo": titulo, "descricao": str(o.get("descricao") or "")[:MAX_SINOPSE], "generos": generos,
            "categorias": categorias, "nota": nota_das_categorias(categorias), "na_biblioteca": o["na_biblioteca"],
            "id_anilist": id_anilist, "capitulos_lidos": lidos}


def validar(corpo):
    if not isinstance(corpo, dict) or corpo.get("versao") != VERSAO:
        raise ValueError(f"Versão incompatível: a página usa a {VERSAO}. Atualize o app ou a página.")
    obras = corpo.get("obras")
    if not isinstance(obras, list) or len(obras) > MAX_OBRAS:
        raise ValueError(f"Envie uma lista com até {MAX_OBRAS} obras.")
    return [_item(o) for o in obras]


def _conferir_queda(novas):
    """Um app recém-instalado, ainda sem o backup, apagaria as notas daqui."""
    antes = [o for o in biblioteca.guardada()["obras"] if o["na_biblioteca"] and not o.get("fora_do_mihon")]
    agora = [o for o in novas if o["na_biblioteca"]]
    for nome, tinha, tem in (("obras", len(antes), len(agora)),
                             ("notas", sum(o["nota"] is not None for o in antes),
                              sum(o["nota"] is not None for o in agora))):
        if tinha >= 10 and tem < tinha * QUEDA_SUSPEITA:
            raise QuedaSuspeita(f"O app enviou {tem} {nome}, mas a página tem {tinha}. "
                                "Restaure o backup no app ou confirme o envio.")


def para_adicionar(recebidas=()):
    """O que foi adicionado pela página e ainda não chegou ao app."""
    no_app = {o["id_anilist"] for o in recebidas}
    return [{"id_anilist": o["id"],
             "titulo": biblioteca.nome_exibido(o),
             "titulos": list(dict.fromkeys(t for t in [*o["title"].values(), *(o.get("synonyms") or [])] if t)),
             "pais": o["countryOfOrigin"], "capa": (o.get("coverImage") or {}).get("medium"),
             "categoria": CATEGORIA_A_LER}
            for o in minha_biblioteca.adicionadas() if o["id"] not in no_app]


def receber(corpo):
    """Guarda a foto enviada pelo app e responde sem esperar o processamento."""
    novas = validar(corpo)
    if corpo.get("confirmar") is not True:
        _conferir_queda(novas)
    resumo = hashlib.sha256(json.dumps(novas, sort_keys=True).encode()).hexdigest()
    agora = time.time()
    with _trava:
        _gravar(RECEBIDO, {"marca": f"{biblioteca.VERSAO}:app:{resumo}", "em": agora, "obras": novas})
        _mudar_config(ultima=agora)
        _iniciar()
    return {"versao": VERSAO, "recebidas": len(novas), "para_adicionar": para_adicionar(novas)}


# --- Processamento -----------------------------------------------------------

def _processar(recebido):
    if biblioteca.guardada()["backup"] != recebido["marca"]:
        with requests.Session() as sessao:
            novas = biblioteca.ligar(recebido["obras"], sessao)
        biblioteca.gravar(novas, recebido["marca"], recebido["em"])
    minha_biblioteca.entregar()
    gosto.montar_se_mudou()


def _trabalhar():
    while True:
        recebido = _ler(RECEBIDO, None)
        erro = None
        if recebido:
            try:
                with biblioteca.atualizando:
                    _processar(recebido)
            except Exception as e:
                print(f"Falha ao processar a sincronização: {e}")
                erro = "Não foi possível atualizar a biblioteca. A próxima sincronização tenta de novo."
        with _trava:
            # Outra foto pode ter chegado durante o processamento.
            if (_ler(RECEBIDO, None) or {}).get("em") == (recebido or {}).get("em"):
                _situacao.update(trabalhando=False, erro=erro)
                return


def _iniciar():
    if not _situacao["trabalhando"]:
        _situacao.update(trabalhando=True, erro=None)
        threading.Thread(target=_trabalhar, daemon=True).start()


def retomar():
    """Termina o que ficou pela metade quando a página foi fechada."""
    recebido = _ler(RECEBIDO, None)
    if recebido and recebido["em"] > (biblioteca.guardada()["dados_de"] or 0):
        with _trava:
            _iniciar()


def situacao():
    c = config()
    return {"ligada": c["ligada"], "senha": c["senha"] if c["ligada"] else None, "ultima": c["ultima"],
            "trabalhando": _situacao["trabalhando"], "erro": _situacao["erro"],
            "faltam_no_app": len(para_adicionar()), "biblioteca": biblioteca.marca_do_arquivo()}
