"""Coleta obras que podem ser sugeridas. Gera data/candidatas.json."""
import json

import requests

from biblioteca import CAMPOS, carregar, consultar, detalhar
from classificador import classificar_varios
from modelo import embeddings_com_cache
from monta_dataset import PASTA_DADOS, com_cache, gravacao_segura

CANDIDATAS = PASTA_DADOS / "candidatas.json"
# (país, ordenação, páginas de 50 obras)
LISTAS = [("KR", "POPULARITY_DESC", 15), ("KR", "SCORE_DESC", 10),
          ("JP", "POPULARITY_DESC", 20), ("JP", "SCORE_DESC", 15),
          ("CN", "POPULARITY_DESC", 6), ("CN", "SCORE_DESC", 3)]
QUERY = f"""query ($pagina: Int, $pais: CountryCode, $ordem: [MediaSort]) {{
  Page(page: $pagina, perPage: 50) {{
    media(type: MANGA, countryOfOrigin: $pais, sort: $ordem, isAdult: false,
          format_not_in: [ONE_SHOT, NOVEL], popularity_greater: 1500) {{ {CAMPOS} }}
  }}
}}"""


def serve(obra):
    return (not obra["isAdult"] and obra["format"] == "MANGA" and bool(obra["description"])
            and obra["status"] != "NOT_YET_RELEASED" and (obra["meanScore"] or 0) >= 60)


def coletar():
    obras = {}
    with requests.Session() as sessao:
        for pais, ordem, paginas in LISTAS:
            for p in range(1, paginas + 1):
                bloco, _ = com_cache(f"candidatas_{pais}_{ordem}_{p}", lambda: consultar(
                    sessao, QUERY, {"pagina": p, "pais": pais, "ordem": [ordem]})["Page"]["media"])
                obras.update({o["id"]: o for o in bloco})
                if not bloco:
                    break
            print(f"{pais} {ordem}: {len(obras)} obras", flush=True)
        preferidas = [o["anilist"] for o in carregar() if (o["nota"] or 0) >= 4 and o["anilist"]]
        ids = {r["mediaRecommendation"]["id"] for o in preferidas
               for r in o["recommendations"]["nodes"] if r["mediaRecommendation"]}
        obras.update(detalhar(sessao, ids - set(obras)))
    return [o for o in obras.values() if serve(o)]


if __name__ == "__main__":
    obras = coletar()
    print(f"{len(obras)} candidatas; analisando as sinopses...", flush=True)
    previsoes = classificar_varios([o["description"] for o in obras], embeddings_com_cache)
    for o, p in zip(obras, previsoes):
        o["previsao"] = p
    with gravacao_segura(CANDIDATAS) as tmp:
        tmp.write_text(json.dumps(obras, ensure_ascii=False), encoding="utf-8")
    print(f"Salvas em {CANDIDATAS}")
