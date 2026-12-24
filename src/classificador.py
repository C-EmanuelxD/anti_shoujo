"""Previsão: recebe uma sinopse em PT ou EN e devolve as probabilidades.

Uso: python src/classificador.py "texto da sinopse"
"""
import sys
from functools import lru_cache

import joblib
from langdetect import DetectorFactory, LangDetectException, detect

from modelo import ARQUIVO_MODELO, gerar_embeddings
from pre_proc import MIN_PALAVRAS, limpar_texto

DetectorFactory.seed = 0  # sem isso o idioma detectado varia entre execuções
MASCULINO, INCERTO, FEMININO = "masculino", "incerto", "feminino"
PALAVRAS_CONFIAVEIS = 25


@lru_cache(maxsize=1)
def carregar():
    if not ARQUIVO_MODELO.exists():
        raise FileNotFoundError("Modelo não encontrado. Rode: python src/treino.py")
    return joblib.load(ARQUIVO_MODELO)


def limites_incerto():
    """Onde começa e termina a faixa "incerto" da probabilidade."""
    return list(carregar()["limites"])


def pela_probabilidade(p, limites):
    """`p` é a chance de ser para mulheres. Os limites já pertencem ao veredito."""
    baixo, alto = limites
    return MASCULINO if p <= baixo else FEMININO if p >= alto else INCERTO


def _aviso(texto):
    if len(texto.split()) < PALAVRAS_CONFIAVEIS:
        return "Texto curto: resultado pouco confiável."
    try:
        if detect(texto) not in ("pt", "en"):
            return "O texto não parece estar em português nem inglês."
    except LangDetectException:
        return "Não foi possível identificar o idioma."
    return None


def classificar_varios(textos, embutir=gerar_embeddings):
    m = carregar()
    limpos = [limpar_texto(t) for t in textos]
    validos = [i for i, t in enumerate(limpos) if len(t.split()) >= MIN_PALAVRAS]
    saida = [{"prob_publico_feminino": None, "prob_protagonista_feminina": None,
              "veredito": INCERTO, "aviso": "Texto curto demais para classificar."}
             for _ in textos]
    if not validos:
        return saida
    usados = [limpos[i] for i in validos]
    E = embutir(usados)
    for i, t, pub, prot in zip(validos, usados, m["publico"].prob(usados, E),
                               m["protagonista"].prob(usados, E)):
        saida[i] = {
            "prob_publico_feminino": round(float(pub), 3),
            "prob_protagonista_feminina": round(float(prot), 3),
            "veredito": pela_probabilidade(pub, m["limites"]),
            "aviso": _aviso(t),
        }
    return saida


def classificar(texto):
    return classificar_varios([texto])[0]


if __name__ == "__main__":
    entrada = " ".join(sys.argv[1:]) or sys.stdin.read()
    r = classificar(entrada)
    if r["prob_publico_feminino"] is not None:
        print(f"Voltado a mulheres:    {r['prob_publico_feminino']:.0%}")
        print(f"Protagonista feminina: {r['prob_protagonista_feminina']:.0%}")
    print(f"Veredito: {r['veredito']}")
    if r["aviso"]:
        print(f"Aviso: {r['aviso']}")
