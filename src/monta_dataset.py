"""Coleta romances com demografia oficial.

- AniList  -> sinopses em inglês (data/obras_anilist.jsonl)
- MangaDex -> sinopses em português (data/obras_mangadex_pt.jsonl)

As duas classes vêm sempre da mesma fonte, para o modelo não aprender a
reconhecer o site. Cada página fica em cache: se a coleta parar, basta rodar
de novo. Uso: python src/monta_dataset.py [anilist|mangadex]
"""
import json
import os
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ / "data"
PASTA_CACHE = PASTA_DADOS / "cache"
SAIDA_ANILIST = PASTA_DADOS / "obras_anilist.jsonl"
SAIDA_MANGADEX = PASTA_DADOS / "obras_mangadex_pt.jsonl"

DEMOGRAFIAS = ["Shoujo", "Josei", "Shounen", "Seinen"]
URL_ANILIST = "https://graphql.anilist.co"
URL_MANGADEX = "https://api.mangadex.org/manga"
TAG_ROMANCE_MANGADEX = "423e2eae-a7a2-4a8b-ac03-a8351462d71d"
MAX_PAGINAS_ANILIST = 100  # a API recusa além de 5.000 itens (100 x 50)
POR_PAGINA_MANGADEX = 100

QUERY = """
query ($page: Int, $tag: String) {
  Page(page: $page, perPage: 50) {
    pageInfo { hasNextPage }
    media(tag: $tag, genre: "Romance", type: MANGA, isAdult: false,
          sort: POPULARITY_DESC) {
      id
      title { romaji english }
      description
      genres
      tags { name rank }
      countryOfOrigin
      format
      popularity
      startDate { year }
      relations { edges { relationType node { id } } }
    }
  }
}
"""


class ErroColeta(RuntimeError):
    """A página falhou de vez. Nunca deve ser confundida com o fim da lista."""


def requisitar(chamada, tentativas=6, dormir=time.sleep):
    """Executa `chamada()` com novas tentativas e devolve o JSON."""
    ultimo = None
    for n in range(tentativas):
        try:
            r = chamada()
            if r.status_code == 429:
                ultimo = "limite de requisições"
                dormir(int(r.headers.get("Retry-After", 60)) + 1)
                continue
            r.raise_for_status()
            dados = r.json()
            if dados.get("errors"):
                raise requests.RequestException(str(dados["errors"])[:300])
            return dados
        except (requests.RequestException, ValueError) as e:
            ultimo = e
            dormir(min(2 ** n, 30))
    raise ErroColeta(f"Falha após {tentativas} tentativas: {ultimo}")


@contextmanager
def gravacao_segura(arquivo):
    """Entrega um temporário e só troca o arquivo no fim: parar no meio não o corrompe."""
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    tmp = arquivo.with_name(f"{arquivo.stem}.{os.getpid()}-{threading.get_ident()}.tmp{arquivo.suffix}")
    try:
        yield tmp
        tmp.replace(arquivo)
    finally:
        tmp.unlink(missing_ok=True)


def com_cache(nome, buscar):
    """Devolve a página do cache ou busca e grava."""
    arquivo = PASTA_CACHE / f"{nome}.json"
    if arquivo.exists():
        return json.loads(arquivo.read_text(encoding="utf-8")), True
    dados = buscar()
    with gravacao_segura(arquivo) as tmp:
        tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return dados, False


def salvar_jsonl(obras, caminho):
    with open(caminho, "w", encoding="utf-8") as f:
        for obra in obras:
            f.write(json.dumps(obra, ensure_ascii=False) + "\n")
    print(f"{len(obras)} obras salvas em {caminho}", flush=True)


def coletar_anilist(sessao):
    obras = {}
    for tag in DEMOGRAFIAS:
        for pagina in range(1, MAX_PAGINAS_ANILIST + 1):
            corpo = {"query": QUERY, "variables": {"page": pagina, "tag": tag}}
            dados, do_cache = com_cache(
                f"anilist_{tag}_{pagina}",
                lambda: requisitar(
                    lambda: sessao.post(URL_ANILIST, json=corpo, timeout=40)
                ),
            )
            bloco = dados["data"]["Page"]
            obras.update({m["id"]: m for m in bloco["media"]})
            if not do_cache:
                time.sleep(2.1)  # limite observado: 30 requisições/min
            if pagina % 10 == 0:
                print(f"AniList {tag} p{pagina}: {len(obras)} obras", flush=True)
            if not bloco["pageInfo"]["hasNextPage"]:
                break
    salvar_jsonl(list(obras.values()), SAIDA_ANILIST)


def simplificar_mangadex(item):
    a = item["attributes"]
    al = (a.get("links") or {}).get("al")
    return {
        "id": item["id"],
        "id_anilist": int(al) if al and al.isdigit() else None,
        "titulo": next(iter(a["title"].values()), ""),
        "descricao": (a.get("description") or {}).get("pt-br"),
        "demografia": a.get("publicationDemographic"),
        "tags": [t["attributes"]["name"].get("en", "") for t in a["tags"]],
        "pais": a.get("originalLanguage"),
    }


def coletar_mangadex(sessao):
    obras = {}
    for demografia in DEMOGRAFIAS:
        pagina = 0
        while True:
            params = {
                "includedTags[]": TAG_ROMANCE_MANGADEX,
                "publicationDemographic[]": demografia.lower(),
                "availableTranslatedLanguage[]": "pt-br",
                "contentRating[]": ["safe", "suggestive"],
                "order[createdAt]": "asc",
                "limit": POR_PAGINA_MANGADEX,
                "offset": pagina * POR_PAGINA_MANGADEX,
            }
            dados, do_cache = com_cache(
                f"mangadex_{demografia}_{pagina}",
                lambda: requisitar(
                    lambda: sessao.get(URL_MANGADEX, params=params, timeout=40)
                ),
            )
            for item in dados["data"]:
                obra = simplificar_mangadex(item)
                if obra["descricao"]:
                    obras[obra["id"]] = obra
            if not do_cache:
                time.sleep(0.5)
            pagina += 1
            if pagina * POR_PAGINA_MANGADEX >= dados["total"]:
                break
        print(f"MangaDex {demografia}: {len(obras)} com sinopse pt-br", flush=True)
    salvar_jsonl(list(obras.values()), SAIDA_MANGADEX)


if __name__ == "__main__":
    escolha = sys.argv[1] if len(sys.argv) > 1 else "tudo"
    if escolha not in ("tudo", "anilist", "mangadex"):
        sys.exit(__doc__)
    with requests.Session() as s:
        s.headers["User-Agent"] = "manga-classifier/1.0"
        if escolha in ("tudo", "mangadex"):
            coletar_mangadex(s)
        if escolha in ("tudo", "anilist"):
            coletar_anilist(s)
