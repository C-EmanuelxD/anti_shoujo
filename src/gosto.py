"""Aprende o gosto a partir das notas e sorteia obras.

Prever a nota exata pelas tags não funcionou: obras S e largadas têm os mesmos
gêneros. O que funciona é aprender o que diferencia as obras preferidas do
resto do catálogo, e somar a nota da AniList para evitar as fracas. Se houver
data/leitores.npz, entra também o que é lido pelas mesmas pessoas, numa votação
por posição (rank voting).

Gera data/sorteio.json com as obras já pontuadas. Uso: python src/gosto.py
"""
import hashlib
import json
import threading
from functools import lru_cache

import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import KFold

import biblioteca
import minha_biblioteca
from candidatas import CANDIDATAS
from classificador import classificar_varios
from leitores import LEITORES, Coleitura
from mihon import CATEGORIA_A_LER
from modelo import embeddings_com_cache
from monta_dataset import PASTA_DADOS

SORTEIO = PASTA_DADOS / "sorteio.json"
REFERENCIA = "nota da AniList"
PERFIL = "perfil + nota da AniList"
VOTACAO = "votação: perfil, leitores e nota da AniList"
GANHO_MINIMO = 0.03  # um critério mais complexo precisa superar o mais simples
PESO_NOTA_ANILIST = 0.5
CATALOGO = -1  # marca as obras que o usuário não avaliou
PESO_LARGADA = 10  # quanto cada obra largada vale contra, frente a uma do catálogo
RELACOES_OUTRA_OBRA = {"CHARACTER", "OTHER"}

GENEROS_PT = {"ação": "Action", "aventura": "Adventure", "comédia": "Comedy", "fantasia": "Fantasy",
              "romance": "Romance", "drama": "Drama", "sobrenatural": "Supernatural", "esportes": "Sports",
              "mistério": "Mystery", "terror": "Horror", "psicológico": "Psychological"}
GENEROS = {"Action", "Adventure", "Comedy", "Drama", "Ecchi", "Fantasy", "Horror", "Mahou Shoujo", "Mecha", "Music",
           "Mystery", "Psychological", "Romance", "Sci-Fi", "Slice of Life", "Sports", "Supernatural", "Thriller"}


def obra_do_backup(o):
    """Usada quando a AniList não reconhece o título com segurança."""
    generos = {GENEROS_PT.get(g.lower(), g) for g in o["generos"]} & GENEROS
    return {"id": None, "title": {"romaji": o["titulo"], "english": None}, "description": o["descricao"],
            "genres": sorted(generos), "tags": [], "countryOfOrigin": None, "meanScore": None, "chapters": None,
            "siteUrl": None, "coverImage": {}, "relations": {"edges": []}}


def caracteristicas(obra):
    c = {f"genero:{g}": 1.0 for g in obra["genres"]}
    c.update({f"tag:{t['name']}": t["rank"] / 100 for t in obra["tags"]})
    if obra["countryOfOrigin"]:
        c[f"pais:{obra['countryOfOrigin']}"] = 1.0
    return c


class Perfil:
    """Regressão logística bem contida: S, A e B contra largadas, D e catálogo.

    S pesa 3, A pesa 2 e B pesa 1. As notas C ficam neutras.
    """

    def fit(self, obras, y):
        peso = np.select([y >= 3, y == CATALOGO, y <= 1], [y - 2, 1, PESO_LARGADA], 0).astype(float)
        usar, gostei = peso > 0, y >= 3
        for lado in (gostei, ~gostei):
            peso[lado] *= usar.sum() / 2 / peso[lado].sum()
        self.vet = DictVectorizer().fit([caracteristicas(o) for o in obras])
        X = self.vet.transform([caracteristicas(o) for o in obras])
        self.modelo = LogisticRegression(C=0.05, max_iter=1000).fit(X[usar], gostei[usar], sample_weight=peso[usar])
        return self

    def prever(self, obras):
        return self.modelo.decision_function(self.vet.transform([caracteristicas(o) for o in obras]))

    def pesos(self):
        return dict(zip(self.vet.get_feature_names_out(), self.modelo.coef_[0]))


def pontuar(perfil, nota, base):
    """Soma perfil e nota na mesma escala. `base` indica as obras do catálogo."""
    def z(v):
        return (v - v[base].mean()) / (v[base].std() or 1)
    return z(perfil) + PESO_NOTA_ANILIST * z(nota)


def votar(perfil, lidas_juntas, nota, base):
    """Rank voting: soma a posição da obra em cada lista, não a pontuação."""
    def posicao(v):
        return np.searchsorted(np.sort(v[base]), v, side="right") / base.sum()
    return (posicao(perfil) + posicao(lidas_juntas)) / 2 + PESO_NOTA_ANILIST * posicao(nota)


def prever_leitores(coleitura, treino, y):
    """`treino` são posições em `y`. Contam S, A e B, com os pesos do Perfil."""
    boas = treino[y[treino] >= 3]
    return coleitura.prever(boas, y[boas] - 2)


def notas_medias(obras):
    return np.array([o["meanScore"] or 70 for o in obras], dtype=float)


def medir(y, p):
    gostei, larguei, catalogo = y >= 4, (y >= 0) & (y <= 1), y == CATALOGO

    def auc(contra):
        usar = gostei | contra
        return round(float(roc_auc_score(gostei[usar], p[usar])), 3)
    corte = np.quantile(p[catalogo], 0.9)
    return {"gostei_x_catalogo": auc(catalogo), "gostei_x_larguei": auc(larguei),
            "preferidas_no_top_10%": round(float((p[gostei] > corte).mean()), 3)}


def comparar(obras, y, coleitura=None, repeticoes=3):
    """Validação cruzada: cada obra é pontuada sem ter sido vista."""
    nota, catalogo = notas_medias(obras), y == CATALOGO
    somas = {PERFIL: np.zeros(len(y))}
    if coleitura:
        somas[VOTACAO] = np.zeros(len(y))
    for semente in range(repeticoes):
        for a, b in KFold(5, shuffle=True, random_state=semente).split(y):
            base = np.zeros(len(y), dtype=bool)
            base[a] = catalogo[a]
            perfil = Perfil().fit([obras[i] for i in a], y[a]).prever(obras)
            somas[PERFIL][b] += pontuar(perfil, nota, base)[b]
            if coleitura:
                juntas = prever_leitores(coleitura, a, y)[:len(y)]  # ela cobre também a lista "a ler"
                somas[VOTACAO][b] += votar(perfil, juntas, nota, base)[b]
    return {REFERENCIA: medir(y, nota), **{nome: medir(y, s) for nome, s in somas.items()}}


def escolher(resultados):
    def media(n):
        return (resultados[n]["gostei_x_catalogo"] + resultados[n]["gostei_x_larguei"]) / 2
    escolhido = REFERENCIA
    for n in (PERFIL, VOTACAO):
        if n in resultados and media(n) - media(escolhido) >= GANHO_MINIMO:
            escolhido = n
    return escolhido


def com_notas(itens):
    """Uma linha por obra: fontes repetidas são unidas e "largada" prevalece."""
    unicas = {}
    for o in itens:
        if o["nota"] is None:
            continue
        chave = o["id_anilist"] or biblioteca.normalizar(o["titulo"])
        obra, notas = unicas.setdefault(chave, (o["anilist"] or obra_do_backup(o), []))
        obra["titulo_mihon"] = o["titulo"]
        notas.append(o["nota"])
    obras = [o for o, _ in unicas.values()]
    return obras, np.array([0 if 0 in n else max(n) for _, n in unicas.values()], dtype=float)


def _relacionadas(obra):
    return {e["node"]["id"] for e in obra["relations"]["edges"]
            if e["relationType"] not in RELACOES_OUTRA_OBRA}


def remover_conhecidas(candidatas, itens):
    """Tira tudo que está no backup, inclusive histórico, e a mesma franquia."""
    ids, titulos = set(), set()
    for o in itens:
        titulos |= {biblioteca.normalizar(v) for v in biblioteca.variantes(o["titulo"])}
        if o["id_anilist"]:
            ids.add(o["id_anilist"])
        if o["anilist"]:
            ids |= _relacionadas(o["anilist"])
    titulos.discard("")

    def conhecida(c):
        nomes = {biblioteca.normalizar(t) for t in [*c["title"].values(), *c["synonyms"]]}
        return c["id"] in ids or bool(_relacionadas(c) & ids) or bool(nomes & titulos)

    return [c for c in candidatas if not conhecida(c)]


def _legivel(nome):
    return nome.split(":", 1)[1]


def motivos(obras, preferidas, pesos):
    """O que mais pesou em cada obra e a preferida mais parecida."""
    vet = DictVectorizer(sparse=False).fit([caracteristicas(o) for o in [*obras, *preferidas]])
    A, B = (vet.transform([caracteristicas(o) for o in x]) for x in (obras, preferidas))
    A, B = (M / np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1e-9) for M in (A, B))
    parecidas = (A @ B.T).argmax(axis=1)
    saida = []
    for o, k in zip(obras, parecidas):
        contrib = {n: v * pesos.get(n, 0) for n, v in caracteristicas(o).items() if not n.startswith("pais:")}
        principais = sorted((n for n in contrib if contrib[n] > 0.005), key=contrib.get, reverse=True)
        saida.append({"pontos_fortes": list(dict.fromkeys(map(_legivel, principais)))[:3],
                      "parecida_com": preferidas[k]["titulo_mihon"]})
    return saida


def _lidas_com(coleitura, avaliadas, notas, leitores, novas):
    """A preferida mais lida junto, só onde os leitores pesaram a favor."""
    boas = np.flatnonzero(notas >= 4)
    corte = np.quantile(leitores[novas], 0.75)
    indices = coleitura.mais_lida_com(boas)[len(avaliadas):]
    return [avaliadas[boas[i]]["titulo_mihon"] if i >= 0 and v >= corte else None
            for i, v in zip(indices, leitores)]


_trava = threading.Lock()


class SemCatalogo(FileNotFoundError):
    """As obras que podem ser sugeridas ainda não foram coletadas."""


def _marca():
    """Muda quando algo que pesa no sorteio muda. Só ler capítulos não refaz nada."""
    obras = [[o["id_anilist"] or 0, o["titulo"], -1 if o["nota"] is None else o["nota"], o["na_biblioteca"],
              CATEGORIA_A_LER in o["categorias"]] for o in biblioteca.carregar() + minha_biblioteca.como_itens()]
    return hashlib.sha256(json.dumps(sorted(obras)).encode()).hexdigest()


def montar():
    """Treina o gosto e grava as obras prontas para o sorteio."""
    with _trava:
        return _montar()


def montar_se_mudou():
    """Refaz o sorteio se obras, notas ou a lista "a ler" mudaram."""
    with _trava:
        if not SORTEIO.exists() or carregar_sorteio().get("marca") != _marca():
            _montar()


def tentar_refazer():
    """Para depois de salvar a biblioteca: devolve o problema em vez de dar a atualização como perdida."""
    try:
        montar_se_mudou()
    except SemCatalogo as e:
        return f"A biblioteca está em dia, mas o sorteio não. {e}"
    except Exception as e:
        print(f"Falha ao refazer o sorteio: {e}")
        return "A biblioteca está em dia, mas o sorteio não pôde ser refeito. Ele tenta de novo na próxima atualização."


def _montar():
    if not CANDIDATAS.exists():
        raise SemCatalogo("Falta o catálogo de obras. Rode: python src/candidatas.py")
    marca = _marca()
    itens = biblioteca.carregar() + minha_biblioteca.como_itens()
    candidatas = remover_conhecidas(json.loads(CANDIDATAS.read_text(encoding="utf-8")), itens)
    a_ler = [o["anilist"] or obra_do_backup(o) for o in itens
             if CATEGORIA_A_LER in o["categorias"] and o["na_biblioteca"]]
    for n, o in enumerate(a_ler):
        o["id"] = o["id"] or -(n + 1)  # sem ID da AniList: número próprio
    for o, p in zip(a_ler, classificar_varios([o["description"] or "" for o in a_ler], embeddings_com_cache)):
        o["previsao"] = p

    avaliadas, notas = com_notas(itens)
    # Sem ligação com a AniList faltam as tags, o que confundiria o perfil.
    ligadas = [i for i, o in enumerate(avaliadas) if o["id"]]
    avaliadas, notas = [avaliadas[i] for i in ligadas], notas[ligadas]
    base_treino = avaliadas + candidatas
    y = np.concatenate([notas, np.full(len(candidatas), CATALOGO)])

    # As obras de `todas` vêm logo depois das avaliadas, na mesma ordem.
    todas = candidatas + a_ler
    coleitura = Coleitura([o["id"] for o in avaliadas + todas]) if LEITORES.exists() else None
    resultados = comparar(base_treino, y, coleitura)
    escolhido = escolher(resultados)
    pontos, pesos, lidas_com = notas_medias(todas), {}, [None] * len(todas)
    if escolhido != REFERENCIA:
        perfil, novas = Perfil().fit(base_treino, y), np.arange(len(todas)) < len(candidatas)
        pesos, nota, previsto = perfil.pesos(), pontos, perfil.prever(todas)
        if escolhido == PERFIL:
            pontos = pontuar(previsto, nota, novas)
        else:
            leitores = prever_leitores(coleitura, np.arange(len(y)), y)[len(avaliadas):]
            pontos = votar(previsto, leitores, nota, novas)
            lidas_com = _lidas_com(coleitura, avaliadas, notas, leitores, novas)

    # Afinidade: posição da obra entre as candidatas novas (100 = a mais afim).
    base = np.sort(pontos[:len(candidatas)])
    posicao = np.searchsorted(base, pontos, side="right") / max(len(base), 1) * 100
    z = (pontos - base.mean()) / (base.std() or 1)
    preferidas = [o for o, n in zip(avaliadas, notas) if n >= 4]
    for o, zi, pi, m, l in zip(todas, z, posicao, motivos(todas, preferidas, pesos), lidas_com):
        o.update(z=round(float(zi), 3), afinidade=int(round(pi)), motivo={**m, "lida_com": l})
        for campo in ("relations", "recommendations", "synonyms"):
            o.pop(campo, None)
    tmp = SORTEIO.with_suffix(".tmp")
    tmp.write_text(json.dumps({
        "marca": marca,
        "criterio": escolhido, "resultados": resultados, "avaliadas": len(notas),
        "pesos": {k: round(float(v), 3) for k, v in sorted(pesos.items(), key=lambda x: -x[1])},
        "novas": candidatas, "a_ler": a_ler}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(SORTEIO)
    return escolhido, resultados


def sortear(obras, quantidade, surpresa, rng=None):
    """Sorteio com pesos exp(z / temperatura), sem repetição (Gumbel top-k).

    surpresa 0 fica quase só no topo da lista; 1 é quase aleatório.
    """
    rng = rng or np.random.default_rng()
    temperatura = 0.15 * (4 / 0.15) ** min(max(surpresa, 0), 1)
    chaves = np.array([o["z"] for o in obras]) / temperatura + rng.gumbel(size=len(obras))
    return [obras[i] for i in np.argsort(-chaves)[:quantidade]]


@lru_cache(maxsize=1)
def _ler_sorteio(_versao):
    return json.loads(SORTEIO.read_text(encoding="utf-8"))


def carregar_sorteio():
    if not SORTEIO.exists():
        raise FileNotFoundError("Sorteio não preparado. Rode: python src/gosto.py")
    return _ler_sorteio(SORTEIO.stat().st_mtime_ns)


if __name__ == "__main__":
    escolhido, resultados = montar()
    for n, r in resultados.items():
        print(f"{n:34s} {r}")
    d = carregar_sorteio()
    print(f"Critério: {escolhido} | {d['avaliadas']} notas | {len(d['novas'])} novas | {len(d['a_ler'])} a ler")
    print("Mais pesam a favor:", list(d["pesos"].items())[:15])
    print("Mais pesam contra:", list(d["pesos"].items())[-15:])
    for o in sorted(d["novas"], key=lambda o: -o["z"])[:15]:
        print(f"  {o['afinidade']} {o['title']['romaji'][:45]} [{o['countryOfOrigin']}] {o['motivo']}")
