"""Limpeza das sinopses e criação dos rótulos.

Gera data/dataset.jsonl, uma linha por sinopse, com:
- publico_feminino: 1 = shoujo/josei, 0 = shounen/seinen
- protagonista_feminina: 1, 0 ou null (ambígua ou desconhecida)
- grupo e divisao: a franquia inteira fica em treino, validação OU teste
"""
import hashlib
import html
import json
import os
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ / "data"
ANILIST = PASTA_DADOS / "obras_anilist.jsonl"
MANGADEX = PASTA_DADOS / "obras_mangadex_pt.jsonl"
DATASET = PASTA_DADOS / "dataset.jsonl"
# Base de mangás de outro projeto (MangaDex e Comix). É opcional e só é lida.
BASE = Path(os.environ.get("BASE_MANGAS", RAIZ.parent / "obter_base_mangas" / "dados" / "catalogo"))
PAISES = {"manga": "JP", "manhwa": "KR", "manhua": "CN"}
IDIOMAS_BASE = {"en": "en", "pt-br": "pt"}

FEMININAS = {"shoujo", "josei"}
MASCULINAS = {"shounen", "seinen"}
TAGS_BL_GL = {"boys' love", "girls' love", "yuri", "yaoi", "shoujo ai", "shounen ai"}
RANK_MINIMO = 50  # votos da AniList: abaixo disso a tag é duvidosa
MIN_PALAVRAS = 12

# Tudo a partir destes marcadores é nota editorial, não história.
_CORTES = re.compile(
    r"\n\s*(?:-{3,}|_{3,}|\*{3,})"
    r"|\b(?:notes?|notas?)\s*:"
    r"|\b(?:included|includes)\s+(?:one[- ]?shots?|extra)"
    r"|\n\W*(?:links?|official|prêmios|awards?)\b[^\n]{0,30}:",
    re.I,
)
_FONTE = re.compile(r"[(\[]\s*(?:source|fonte|from|written by|adapted from)\b[^)\]]*[)\]]", re.I)
_LINK_MD = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_URL = re.compile(r"https?://\S+|www\.\S+")
_ROTULO = re.compile(r"\b(?:sh[oō]u?jo|sh[oō]u?nen|josei|seinen)(?:[- ]ai)?\b", re.I)


def limpar_texto(texto):
    """Deixa só a história: sem HTML, créditos, notas, links ou rótulos."""
    if not texto:
        return ""
    t = html.unescape(html.unescape(texto))
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    corte = _CORTES.search(t)
    # Marcador logo no início: cortar ali apagaria a sinopse inteira.
    if corte and len(t[: corte.start()].split()) >= MIN_PALAVRAS:
        t = t[: corte.start()]
    t = _LINK_MD.sub(r"\1", t)
    t = _URL.sub(" ", t)
    t = _FONTE.sub(" ", t)
    t = _ROTULO.sub(" ", t)
    t = re.sub(r"~!|!~|[*_#\u200b]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def rotulo_publico(demografias):
    """1 = feminino, 0 = masculino, None = sem demografia ou dos dois lados."""
    d = {x.lower() for x in demografias}
    fem, masc = bool(d & FEMININAS), bool(d & MASCULINAS)
    return None if fem == masc else int(fem)


def tags_confiaveis(tags):
    return {t["name"].lower() for t in tags or [] if (t.get("rank") or 0) >= RANK_MINIMO}


def rotulo_protagonista(tags):
    nomes = tags_confiaveis(tags)
    fem, masc = "female protagonist" in nomes, "male protagonist" in nomes
    return None if fem == masc else int(fem)


def eh_bl_gl(nomes):
    return bool({n.lower() for n in nomes} & TAGS_BL_GL)


class Grupos:
    """Union-find: junta obras ligadas direta ou indiretamente."""

    def __init__(self):
        self.pai = {}

    def achar(self, x):
        self.pai.setdefault(x, x)
        while self.pai[x] != x:
            self.pai[x] = self.pai[self.pai[x]]
            x = self.pai[x]
        return x

    def unir(self, a, b):
        a, b = sorted((self.achar(a), self.achar(b)))
        self.pai[b] = a


def divisao(grupo):
    """15% de teste, por hash: estável mesmo que o dataset cresça.

    Treino e validação são usados juntos, com validação cruzada.
    """
    n = int(hashlib.md5(grupo.encode()).hexdigest(), 16) % 100
    return "treino" if n < 70 else "validacao" if n < 85 else "teste"


def linhas_da_base(caminho):
    """Lê a base externa, pulando linhas em branco ou cortadas."""
    if not caminho.exists():
        return
    with open(caminho, encoding="utf-8") as f:
        for linha in f:
            try:
                yield json.loads(linha)
            except ValueError:
                continue


def id_anilist_da_base(obra):
    valor = str(obra["ids"].get("anilist") or "")
    return int(valor) if valor.isdigit() else None


def titulos_da_base(obra):
    """Títulos muito curtos coincidem por acaso e uniriam obras diferentes."""
    return {t.lower().strip() for t in [obra["titulo"], *obra["titulos_alternativos"]] if t and len(t) > 3}


def eh_romance_da_base(obra):
    return "romance" in {g.lower() for g in obra["generos"]}


def montar(anilist, mangadex, base=()):
    """Recebe as obras brutas e devolve as linhas do dataset."""
    grupos = Grupos()
    protagonista, bl_gl, linhas = {}, set(), []

    for o in anilist:
        chave = f"al{o['id']}"
        for r in o["relations"]["edges"]:
            if r["relationType"] != "CHARACTER":  # crossovers uniriam tudo
                grupos.unir(chave, f"al{r['node']['id']}")
        for titulo in set(filter(None, o["title"].values())):
            grupos.unir(chave, "titulo:" + titulo.lower().strip())
        protagonista[o["id"]] = rotulo_protagonista(o["tags"])
        if eh_bl_gl(tags_confiaveis(o["tags"])):
            bl_gl.add(o["id"])
            continue
        linhas.append({
            "chave": chave, "idioma": "en", "titulo": o["title"]["romaji"],
            "texto": limpar_texto(o["description"]),
            "publico_feminino": rotulo_publico(tags_confiaveis(o["tags"])),
            "protagonista_feminina": protagonista[o["id"]],
            "pais": o["countryOfOrigin"], "formato": o["format"],
        })

    for o in mangadex:
        chave = f"md{o['id']}"
        if o["id_anilist"]:
            grupos.unir(chave, f"al{o['id_anilist']}")
        if o["titulo"]:
            grupos.unir(chave, "titulo:" + o["titulo"].lower().strip())
        if eh_bl_gl(o["tags"]) or o["id_anilist"] in bl_gl:
            continue
        linhas.append({
            "chave": chave, "idioma": "pt", "titulo": o["titulo"],
            "texto": limpar_texto(o["descricao"]),
            "publico_feminino": rotulo_publico([o["demografia"] or ""]),
            "protagonista_feminina": protagonista.get(o["id_anilist"]),
            "pais": o["pais"], "formato": None,
        })

    # Por último: em sinopses repetidas, fica a que já existia.
    for o in base:
        chave, i = f"md{o['ids']['mangadex']}", id_anilist_da_base(o)
        if i is not None:
            grupos.unir(chave, f"al{i}")
        for titulo in titulos_da_base(o):
            grupos.unir(chave, "titulo:" + titulo)
        idioma = IDIOMAS_BASE.get(o["idioma_sinopse"])
        if (idioma is None or not eh_romance_da_base(o) or o["classificacao"] == "erotica"
                or eh_bl_gl(o["generos"] + o["temas"]) or i in bl_gl):
            continue
        linhas.append({
            "chave": chave, "idioma": idioma, "titulo": o["titulo"],
            "texto": limpar_texto(o["sinopse"]),
            "publico_feminino": rotulo_publico(o["demografia"]),
            "protagonista_feminina": protagonista.get(i),
            "pais": PAISES.get(o["tipo"], "JP"), "formato": None,
        })

    vistos, finais = set(), []
    for linha in linhas:
        texto = linha["texto"].lower()
        if linha["publico_feminino"] is None or len(texto.split()) < MIN_PALAVRAS:
            continue
        grupos.unir(linha["chave"], "texto:" + texto)
        if texto not in vistos:
            vistos.add(texto)
            finais.append(linha)
    # Só depois de todas as uniões os grupos são definitivos.
    for linha in finais:
        linha["grupo"] = grupos.achar(linha["chave"])
        linha["divisao"] = divisao(linha["grupo"])
    return finais


def ler_jsonl(caminho):
    with open(caminho, encoding="utf-8") as f:
        return [json.loads(linha) for linha in f]


if __name__ == "__main__":
    import pandas as pd

    dados = montar(ler_jsonl(ANILIST), ler_jsonl(MANGADEX), linhas_da_base(BASE / "mangadex.jsonl"))
    with open(DATASET, "w", encoding="utf-8") as f:
        for linha in dados:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    df = pd.DataFrame(dados)
    print(f"{len(df)} sinopses em {DATASET}")
    print(df.groupby(["idioma", "divisao", "publico_feminino"]).size().unstack())
    print("\nProtagonista feminina x público feminino:")
    print(df.groupby(["idioma", "protagonista_feminina", "publico_feminino"]).size().unstack())
    print("\nMaiores franquias:", df.grupo.value_counts().head(5).tolist())
