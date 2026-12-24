import time

import requests
from .query import Query

def obra_request(nome: str) -> tuple[dict, int]:
    """
        <h2>obra_request</h2>
        <p><strong>Parametros</strong>: <br>nome: str - Nome da obra a ser consultada</p>

        <p><strong>Descrição:</strong> Chamado de API para obter as obras de acordo com o nome passado.

        <h3>Retorno: (JSON com informações da obra, a partir de id), status (200, 404) </h3>
    """

    url_anilsit = "https://graphql.anilist.co"

    variaveis = {
        "nome" : nome
    }
    try:
        for tentativa in range(2):
            resposta = requests.post(url_anilsit, json={
                'query': Query,
                'variables': variaveis
                }, timeout=30)
            if resposta.status_code != 429 or tentativa == 1:
                break
            # A AniList aceita cerca de 30 requisições por minuto.
            time.sleep(min(int(resposta.headers.get("Retry-After", 60)), 60) + 1)

        if not resposta.ok and not resposta.status_code == 404:
            raise Exception(f"Status code: {resposta.status_code}")
        
        resposta_query = resposta.json()

        if "errors" in resposta_query:
            erro_query = resposta_query["errors"]
            if erro_query and isinstance(erro_query, list) and len(erro_query) > 0:
                if erro_query[0].get('status') == 404:
                    return {}, 404
            
            return {}, erro_query[0].get('status', 500)
            

        else:
            return resposta_query["data"]["Media"], 200

    except Exception as e:
        raise Exception(f"Erro na requisição: {e}")
