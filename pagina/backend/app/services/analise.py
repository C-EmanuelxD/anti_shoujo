"""Ponte entre a página e o classificador do projeto anti_shoujo_AI."""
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
import leitura_gemini  # noqa: E402
import minha_biblioteca  # noqa: E402,F401
import publico  # noqa: E402
import sincronizacao  # noqa: E402,F401
from biblioteca import nome_exibido  # noqa: E402,F401
from classificador import FEMININO, INCERTO, MASCULINO, classificar, classificar_varios, limites_incerto  # noqa: E402
from gosto import carregar_sorteio, montar_se_mudou, sortear  # noqa: E402,F401
from pre_proc import FEMININAS, MASCULINAS, eh_bl_gl, limpar_texto, rotulo_protagonista, rotulo_publico, tags_confiaveis  # noqa: E402


def atualizar_biblioteca():
    """Relê o backup do Mihon, se houver um novo, e refaz o perfil de gosto."""
    mudou = biblioteca.atualizar()
    # Mesmo sem backup novo: a tentativa anterior pode ter parado antes desta parte.
    return {"atualizada": mudou, "aviso": gosto.tentar_refazer()}


def analisar_texto(texto):
    analise = {**classificar(texto), "limites": limites_incerto()}
    return leitura_gemini.reforcar([limpar_texto(texto)], [analise])[0]


def _so_com_a_sinopse(obra, conhecido):
    return (rotulo_publico(tags_confiaveis(obra.tags)) is None
            and obra.id not in conhecido["demografia"] and obra.id not in conhecido["leitores"])


def analisar_obras(obras, analises=None):
    """Devolve uma análise por obra, com a melhor fonte disponível:
    demografia oficial, depois quem lê a obra e, por último, a sinopse.

    `analises` recebe previsões já calculadas, para não rodar o modelo de novo.
    """
    if analises is None:
        analises = classificar_varios([o.sinopse for o in obras])
        conhecido = publico.carregar()
        duvidas = [(o, a) for o, a in zip(obras, analises) if _so_com_a_sinopse(o, conhecido)]
        leitura_gemini.reforcar([limpar_texto(o.sinopse) for o, _ in duvidas], [a for _, a in duvidas])
    conhecido = publico.carregar()
    for obra, a in zip(obras, analises):
        nomes = tags_confiaveis(obra.tags)
        a.setdefault("limites", limites_incerto())
        a["demografia"] = (sorted(n.capitalize() for n in nomes & (FEMININAS | MASCULINAS))
                           or conhecido["demografia"].get(obra.id, []))
        oficial = rotulo_publico(a["demografia"])
        a["origem_veredito"] = "texto"
        p = a["prob_leitores"] = conhecido["leitores"].get(obra.id)
        if p is not None:
            a["limites"] = conhecido["limites"]
        if oficial is not None:
            a["veredito"] = FEMININO if oficial else MASCULINO
            a["origem_veredito"] = "demografia oficial"
        elif p is not None:
            baixo, alto = a["limites"]
            a["veredito"] = MASCULINO if p <= baixo else FEMININO if p >= alto else INCERTO
            a["origem_veredito"] = "leitores"
        prot = rotulo_protagonista(obra.tags)
        a["protagonista_tag"] = None if prot is None else ("feminina" if prot else "masculina")
        a["tags_filtradas"] = obra.tagsFiltradas()

        # Os avisos falam da estimativa pela sinopse; quem lê vale para qualquer gênero.
        do_texto = a.pop("aviso", None)
        avisos = [do_texto] if do_texto and a["origem_veredito"] != "leitores" else []
        if "Romance" not in obra.generos and a["origem_veredito"] != "leitores":
            avisos.append("Não é romance: o modelo só foi treinado com romances.")
        if eh_bl_gl(nomes):
            avisos.append("BL/GL: ficou fora do treino do modelo.")
        a["aviso"] = " ".join(avisos) or None
    return analises
