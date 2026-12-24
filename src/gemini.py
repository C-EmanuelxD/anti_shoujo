"""Pedidos ao Gemini (plano gratuito), com cache, ritmo e novas tentativas.

A chave fica em GEMINI_API_KEY, no ambiente ou no arquivo .env da raiz.
Mande só dados públicos das obras: no plano gratuito, o Google pode usar o
conteúdo enviado. Notas e biblioteca do usuário nunca devem sair daqui.
"""
import hashlib
import json
import os
import re
import threading
import time
from contextlib import suppress

import requests

from monta_dataset import PASTA_CACHE, RAIZ, gravacao_segura

URL = "https://generativelanguage.googleapis.com/v1beta/models/"
MODELO = "gemini-3.5-flash-lite"
POR_MINUTO = 14  # o plano gratuito permite 15 nos modelos Flash-Lite
CACHE = PASTA_CACHE / "gemini"

_trava = threading.Lock()
_proximo = {}


class ErroGemini(RuntimeError):
    """O Gemini não respondeu. Quem chama deve seguir sem ele."""


class CotaEsgotada(ErroGemini):
    """Acabou a cota do dia: não adianta insistir."""


def chave():
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    arquivo = RAIZ / ".env"
    if arquivo.exists():
        achado = re.search(r"^\s*GEMINI_API_KEY\s*=\s*[\"']?([^\"'\s]+)", arquivo.read_text(encoding="utf-8-sig"), re.M)
        if achado:
            return achado.group(1)
    return None


def _esperar_vez(modelo):
    with _trava:
        agora = time.monotonic()
        vez = max(_proximo.get(modelo, 0), agora)
        _proximo[modelo] = vez + 60 / POR_MINUTO
    time.sleep(vez - agora)


def _cota_diaria(resposta):
    try:
        detalhes = resposta.json()["error"].get("details", [])
    except (ValueError, KeyError):
        return False
    ids = [v.get("quotaId", "") for d in detalhes for v in d.get("violations", [])]
    return bool(ids) and all("PerDay" in i for i in ids)


def perguntar(instrucao, conteudo, esquema, modelo=MODELO, tentativas=4, prazo=60, cache=True):
    """Devolve a resposta já no formato de `esquema` (JSON)."""
    corpo = {
        "systemInstruction": {"parts": [{"text": instrucao}]},
        "contents": [{"role": "user", "parts": [{"text": conteudo}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": esquema},
    }
    nome = hashlib.md5(json.dumps([modelo, corpo], sort_keys=True).encode()).hexdigest()
    arquivo = CACHE / f"{nome}.json"
    if cache and arquivo.exists():
        with suppress(ValueError):  # cortado no meio por uma versão antiga: pergunta de novo
            return json.loads(arquivo.read_text(encoding="utf-8"))
    segredo = chave()
    if not segredo:
        raise ErroGemini("Falta GEMINI_API_KEY no arquivo .env.")
    ultimo = "sem resposta"
    for n in range(tentativas):
        _esperar_vez(modelo)
        try:
            r = requests.post(f"{URL}{modelo}:generateContent", json=corpo, timeout=prazo,
                              headers={"x-goog-api-key": segredo})
        except requests.RequestException as e:
            ultimo = type(e).__name__
            continue
        if r.ok:
            try:
                saida = json.loads(r.json()["candidates"][0]["content"]["parts"][-1]["text"])
            except (KeyError, IndexError, ValueError):
                ultimo = "resposta fora do formato"
                continue
            if cache:
                with suppress(OSError), gravacao_segura(arquivo) as tmp:  # sem cache, a resposta ainda vale
                    tmp.write_text(json.dumps(saida, ensure_ascii=False), encoding="utf-8")
            return saida
        ultimo = f"HTTP {r.status_code}"
        if r.status_code == 429 and _cota_diaria(r):
            raise CotaEsgotada(f"Cota diária do {modelo} esgotada.")
        if r.status_code not in (429, 500, 502, 503, 504):
            break
        if n < tentativas - 1:
            time.sleep(min(5 * 2 ** n, 30))
    raise ErroGemini(f"{modelo}: {ultimo}")
