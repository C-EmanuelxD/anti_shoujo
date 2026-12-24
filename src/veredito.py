"""A quem uma obra é voltada: a regra central do projeto.

Vale a melhor fonte disponível: demografia oficial, depois quem lê a obra e, por
último, a sinopse. As obras vêm no formato da AniList. Quem mostra ou sorteia só
usa a resposta: `reprovada` já diz se dá para esconder a obra por ser para mulheres.
"""
import leitura_gemini
import publico
from classificador import FEMININO, MASCULINO, classificar_varios, limites_incerto, pela_probabilidade
from pre_proc import FEMININAS, MASCULINAS, eh_bl_gl, limpar_texto, rotulo_protagonista, rotulo_publico, tags_confiaveis

OFICIAL, LEITORES, SINOPSE = "demografia oficial", "leitores", "texto"


def _demografia(obra, conhecido):
    nas_tags = tags_confiaveis(obra["tags"]) & (FEMININAS | MASCULINAS)
    return sorted(n.capitalize() for n in nas_tags) or conhecido["demografia"].get(obra["id"], [])


def _fonte(obra, conhecido):
    """A ordem das fontes é decidida só aqui."""
    if rotulo_publico(_demografia(obra, conhecido)) is not None:
        return OFICIAL
    return LEITORES if obra["id"] in conhecido["leitores"] else SINOPSE


def _aviso(obra, previsao, fonte):
    """Fala da estimativa pela sinopse; quem lê vale para qualquer gênero."""
    avisos = []
    if fonte != LEITORES:
        avisos.append(previsao.get("aviso"))
        if "Romance" not in (obra["genres"] or []):
            avisos.append("Não é romance: o modelo só foi treinado com romances.")
    if eh_bl_gl(tags_confiaveis(obra["tags"])):
        avisos.append("BL/GL: ficou fora do treino do modelo.")
    return " ".join(filter(None, avisos)) or None


def decidir(obra, previsao, conhecido):
    """`previsao` é a da sinopse, com os seus limites; `conhecido` vem de `publico.carregar`."""
    fonte, demografia = _fonte(obra, conhecido), _demografia(obra, conhecido)
    p = conhecido["leitores"].get(obra["id"])
    if fonte == OFICIAL:
        veredito = FEMININO if rotulo_publico(demografia) else MASCULINO
    elif fonte == LEITORES:
        veredito = pela_probabilidade(p, conhecido["limites"])
    else:
        veredito = previsao["veredito"]
    protagonista = rotulo_protagonista(obra["tags"])
    return {
        **previsao, "veredito": veredito, "origem_veredito": fonte, "demografia": demografia, "prob_leitores": p,
        "limites": previsao["limites"] if p is None else conhecido["limites"],
        "protagonista_tag": None if protagonista is None else "feminina" if protagonista else "masculina",
        "aviso": _aviso(obra, previsao, fonte),
        # Fora do romance, a sinopse sozinha é só um palpite: esconder uma boa obra é o pior erro.
        "reprovada": veredito == FEMININO and (fonte != SINOPSE or "Romance" in (obra["genres"] or []))}


def avaliar(obras, previsoes=None):
    """Um veredito por obra. Com `previsoes` já calculadas, não roda o modelo nem o Gemini."""
    conhecido = publico.carregar()
    if previsoes is None:
        previsoes = classificar_varios([o["description"] for o in obras])
        duvidas = [(o, p) for o, p in zip(obras, previsoes) if _fonte(o, conhecido) == SINOPSE]
        leitura_gemini.reforcar([limpar_texto(o["description"]) for o, _ in duvidas], [p for _, p in duvidas])
    limites = limites_incerto()
    return [decidir(o, {"limites": limites, **p}, conhecido) for o, p in zip(obras, previsoes)]


def da_sinopse(texto):
    """Para um texto solto, sem obra conhecida."""
    previsao = {**classificar_varios([texto])[0], "limites": limites_incerto()}
    return leitura_gemini.reforcar([limpar_texto(texto)], [previsao])[0]
