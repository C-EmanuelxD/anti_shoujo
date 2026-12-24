"""Ponte entre a página e o projeto anti_shoujo_AI. As regras ficam em `src/`."""
import os
import sys
from pathlib import Path

PASTA_IA = Path(os.environ.get(
    "ANTI_SHOUJO_AI",
    Path(__file__).resolve().parents[4],
))
sys.path.insert(0, str(PASTA_IA / "src"))

import biblioteca  # noqa: E402
import gosto  # noqa: E402
import insight  # noqa: E402,F401
import minha_biblioteca  # noqa: E402,F401
import sincronizacao  # noqa: E402,F401
import veredito  # noqa: E402
from biblioteca import nome_exibido  # noqa: E402,F401
from classificador import classificar  # noqa: E402,F401
from gosto import carregar_sorteio, montar_se_mudou, sortear  # noqa: E402,F401
from models.obraModel import Obra  # noqa: E402


def atualizar_biblioteca():
    """Relê o backup do Mihon, se houver um novo, e refaz o perfil de gosto."""
    mudou = biblioteca.atualizar()
    # Mesmo sem backup novo: a tentativa anterior pode ter parado antes desta parte.
    return {"atualizada": mudou, "aviso": gosto.tentar_refazer()}


def apresentar(brutas, previsoes=None):
    """Cada obra da AniList como a página a mostra, com o veredito e as tags do seu filtro."""
    return [{**o.getObra(), **v, "tags_filtradas": o.tagsFiltradas()}
            for o, v in zip(map(Obra.transformarDict, brutas), veredito.avaliar(brutas, previsoes))]
