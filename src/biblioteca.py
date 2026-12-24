"""Liga cada obra do backup do Mihon à AniList. Gera data/biblioteca.json.

Só títulos e IDs são enviados. Notas e histórico ficam no computador.
"""
import hashlib
import json
import re
import threading
import time
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher

import requests

from mihon import backup_mais_recente, ler_backup
from monta_dataset import PASTA_CACHE, PASTA_DADOS, URL_ANILIST, com_cache, requisitar
from pre_proc import BASE, id_anilist_da_base, linhas_da_base

BIBLIOTECA = PASTA_DADOS / "biblioteca.json"
SEMELHANCA_MINIMA = 0.85
VERSAO = 3  # aumente ao mudar a ligação, para o backup ser relido
PAUSA = 2.1  # limite observado: 30 requisições/min

atualizando = threading.Lock()  # uma atualização por vez, do backup ou do app
_arquivo = threading.Lock()  # só durante ler, mudar e gravar

CAMPOS = """id title { romaji english } synonyms genres tags { name rank }
  countryOfOrigin popularity meanScore format chapters status siteUrl isAdult
  coverImage { medium } description
  relations { edges { relationType node { id } } }
  recommendations(perPage: 8, sort: RATING_DESC) { nodes { mediaRecommendation { id } } }"""


def consultar(sessao, query, variaveis):
    corpo = {"query": query, "variables": variaveis}
    dados = requisitar(lambda: sessao.post(URL_ANILIST, json=corpo, timeout=40))["data"]
    time.sleep(PAUSA)
    return dados


def normalizar(titulo):
    t = unicodedata.normalize("NFKD", (titulo or "").lower().replace("’", "'"))
    return re.sub(r"[^a-z0-9]+", " ", t.encode("ascii", "ignore").decode()).strip()


def variantes(titulo):
    """O título, sem "(Colored)" e afins, e cada lado de "Coreano – Inglês"."""
    limpo = re.sub(r"\s*[(\[](?:colou?red|official|uncensored|webtoon)[^)\]]*[)\]]", "", titulo, flags=re.I).strip()
    partes = [p.strip() for p in re.split(r"\s[–—]\s", limpo)]
    return list(dict.fromkeys([limpo, *(p for p in partes if len(p.split()) >= 2)]))


def buscas_curtas(titulo):
    """Só o começo do título: a busca da AniList falha com grafias diferentes.

    Serve para achar opções; a semelhança é sempre medida no título inteiro.
    """
    inicio = re.split(r"[~(:]", titulo)[0].strip()
    palavras = normalizar(titulo).split()
    return [b for b in dict.fromkeys([inicio, " ".join(palavras[:4]), " ".join(palavras[:2])]) if len(b) > 3]


def melhor_correspondencia(titulo, opcoes):
    """Devolve (semelhança, obra). Na dúvida entre mangá e novel, fica o mangá."""
    alvos = [n for n in map(normalizar, variantes(titulo)) if n]
    melhor = (0.0, None)
    for o in sorted(opcoes, key=lambda o: o.get("format") == "NOVEL"):
        nomes = [n for n in map(normalizar, [*o["title"].values(), *(o.get("synonyms") or [])]) if n]
        s = max((SequenceMatcher(None, a, n).ratio() for a in alvos for n in nomes), default=0.0)
        if s > melhor[0]:
            melhor = (s, o)
    return melhor


def _nome_cache(titulo):
    return "busca_" + hashlib.md5(titulo.lower().encode()).hexdigest()


def buscar_titulos(sessao, titulos):
    """Várias buscas por requisição; cada título fica no cache separadamente."""
    unicos = list(dict.fromkeys(titulos))
    faltam = [t for t in unicos if not (PASTA_CACHE / f"{_nome_cache(t)}.json").exists()]
    for i in range(0, len(faltam), 5):
        lote = faltam[i:i + 5]
        params = ", ".join(f"$s{k}: String" for k in range(len(lote)))
        corpo = " ".join(
            f"a{k}: Page(perPage: 5) {{ media(search: $s{k}, type: MANGA) "
            "{ id title { romaji english } synonyms format } }" for k in range(len(lote)))
        dados = consultar(sessao, f"query ({params}) {{ {corpo} }}", {f"s{k}": t for k, t in enumerate(lote)})
        for k, t in enumerate(lote):
            com_cache(_nome_cache(t), lambda: dados[f"a{k}"]["media"])
        print(f"  busca {min(i + 5, len(faltam))}/{len(faltam)}", flush=True)
    return {t: com_cache(_nome_cache(t), dict)[0] for t in unicos}


def detalhar(sessao, ids):
    """Dados completos das obras, com cache por obra."""
    ids = list(dict.fromkeys(ids))
    faltam = [i for i in ids if not (PASTA_CACHE / f"obra_{i}.json").exists()]
    query = f"query ($ids: [Int]) {{ Page(perPage: 25) {{ media(id_in: $ids, type: MANGA) {{ {CAMPOS} }} }} }}"
    for i in range(0, len(faltam), 25):
        for o in consultar(sessao, query, {"ids": faltam[i:i + 25]})["Page"]["media"]:
            com_cache(f"obra_{o['id']}", lambda: o)
        print(f"  detalhes {min(i + 25, len(faltam))}/{len(faltam)}", flush=True)
    arquivos = {i: PASTA_CACHE / f"obra_{i}.json" for i in ids}
    return {i: json.loads(a.read_text(encoding="utf-8")) for i, a in arquivos.items() if a.exists()}


def _compacto(titulo):
    """Sem espaços: "Dou ka Ore wo" e "Douka Orewo" são o mesmo título."""
    return normalizar(titulo).replace(" ", "")


def _palavras(texto):
    return set(re.findall(r"[a-z]{4,}", (texto or "").lower()))


def ligar_pela_base(obras, base=None):
    """Acha o ID da AniList pelos títulos alternativos da base de mangás.

    Ela conhece nomes em português, coreano romanizado etc., que a busca da
    AniList não encontra. Só vale título igual; havendo mais de uma obra com o
    mesmo título, decide a sinopse mais parecida.
    """
    pendentes = [o for o in obras if not o["id_anilist"]]
    procurados = {}
    for n, o in enumerate(pendentes):
        for v in variantes(o["titulo"]):
            if len(_compacto(v)) >= 6:
                procurados.setdefault(_compacto(v), set()).add(n)
    achados = {}
    for arquivo in ("mangadex.jsonl", "comix.jsonl") if procurados else ():
        for b in linhas_da_base((base or BASE) / arquivo):
            i = id_anilist_da_base(b)
            if i is None:
                continue
            for t in filter(None, [b["titulo"], *b["titulos_alternativos"]]):
                # O subtítulo costuma faltar no Mihon; exige um começo longo.
                inicio = _compacto(re.split(r"[:~]", t)[0])
                for chave in {_compacto(t), inicio if len(inicio) >= 15 else ""}:
                    for n in procurados.get(chave, ()):
                        a, c = _palavras(pendentes[n]["descricao"]), _palavras(b["sinopse"])
                        comum = len(a & c) / max(min(len(a), len(c)), 1)
                        opcoes = achados.setdefault(n, {})
                        opcoes[i] = max(opcoes.get(i, 0), comum)
    for n, opcoes in achados.items():
        pendentes[n]["id_anilist"], pendentes[n]["ligacao"] = max(opcoes, key=opcoes.get), "base"
    return len(achados)


def ligar(obras, sessao):
    sem_id = [o for o in obras if not o["id_anilist"]]
    for o in obras:
        o["ligacao"] = "rastreador" if o["id_anilist"] else "nenhuma"
    for termos in (variantes, buscas_curtas):
        pendentes = [o for o in sem_id if not o["id_anilist"]]
        achados = buscar_titulos(sessao, [v for o in pendentes for v in termos(o["titulo"])])
        for o in pendentes:
            opcoes = {m["id"]: m for v in termos(o["titulo"]) for m in achados[v]}
            s, m = melhor_correspondencia(o["titulo"], opcoes.values())
            if s >= o.get("semelhanca", 0) and m:
                o["semelhanca"], o["mais_parecida"] = round(s, 2), m["title"]["romaji"]
            if s >= SEMELHANCA_MINIMA:
                o["id_anilist"], o["ligacao"] = m["id"], "titulo"
    ligar_pela_base(obras)
    detalhes = detalhar(sessao, [o["id_anilist"] for o in obras if o["id_anilist"]])
    for o in obras:
        o["anilist"] = detalhes.get(o["id_anilist"])
    return obras


def assinatura(caminho):
    return f"{VERSAO}:{caminho.name}:{caminho.stat().st_mtime_ns}"


def data_do_backup(caminho):
    """A do nome do arquivo: copiar um backup antigo pode mudar a data dele."""
    achada = re.search(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}", caminho.name)
    try:
        return datetime.strptime(achada[0], "%Y-%m-%d_%H-%M").timestamp()
    except (TypeError, ValueError):
        return caminho.stat().st_mtime


def guardada():
    """O arquivo inteiro. `dados_de` só existe depois da primeira sincronização com o app."""
    vazia = {"backup": None, "dados_de": None, "obras": []}
    return {**vazia, **json.loads(BIBLIOTECA.read_text(encoding="utf-8"))} if BIBLIOTECA.exists() else vazia


def marca_do_arquivo():
    """Muda sempre que a biblioteca é regravada."""
    return str(BIBLIOTECA.stat().st_mtime_ns) if BIBLIOTECA.exists() else None


class _Grupo:
    """Diz se uma obra está numa lista, pelo ID da AniList ou, sem ele, pelo título."""

    def __init__(self, obras):
        self.ids, self.titulos = set(), {}
        for o in obras:
            self.ids.add(o["id_anilist"])
            self.titulos.setdefault(self._titulo(o), []).append(o["id_anilist"])
        self.ids.discard(None)

    @staticmethod
    def _titulo(o):
        return normalizar(o["titulo"]) or o["titulo"]

    def __contains__(self, o):
        # Mesmo título com IDs diferentes são obras diferentes.
        return o["id_anilist"] in self.ids or any(
            not (o["id_anilist"] and i) for i in self.titulos.get(self._titulo(o), ()))


def juntar(novas, anteriores):
    """O que sumiu do Mihon continua aqui, com a nota, marcado como `fora_do_mihon`.

    Assim um erro de um lado não apaga o outro, e obras já vistas nunca voltam
    como novidade. Trocar a fonte de uma obra no Mihon não conta como sumiço.
    """
    na_biblioteca, conhecidas = _Grupo(o for o in novas if o["na_biblioteca"]), _Grupo(novas)
    sairam = [{**o, "fora_do_mihon": True} for o in anteriores if o["na_biblioteca"] and o not in na_biblioteca]
    historico = [o for o in anteriores if not o["na_biblioteca"] and o not in conhecidas]
    repetidas = _Grupo(sairam)
    return [o for o in novas if o["na_biblioteca"] or o not in repetidas] + sairam + historico


def _gravar(dados):
    tmp = BIBLIOTECA.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    tmp.replace(BIBLIOTECA)


def gravar(obras, marca, dados_de=None):
    with _arquivo:
        if dados_de is not None:
            obras = juntar(obras, guardada()["obras"])
        _gravar({"backup": marca, "dados_de": dados_de, "obras": obras})


def mudar_fora_do_mihon(titulo, id_anilist, guardar):
    """Tira da biblioteca, ou devolve, uma obra que já saiu do Mihon. A nota continua valendo."""
    de, para = ("tirada_daqui", "fora_do_mihon") if guardar else ("fora_do_mihon", "tirada_daqui")
    with _arquivo:
        dados = guardada()
        alvos = [o for o in dados["obras"] if o.get(de) and (o["titulo"], o["id_anilist"]) == (titulo, id_anilist)]
        for o in alvos:
            o.pop(de)
            o.update({para: True, "na_biblioteca": guardar})
        if alvos:
            _gravar(dados)
    return bool(alvos)


def atualizar():
    """Relê o backup mais recente. Devolve False se ele não traz nada novo."""
    arquivo = backup_mais_recente()
    marca, atual = assinatura(arquivo), guardada()
    if atual["backup"] == marca:
        return False
    data = data_do_backup(arquivo) if atual["dados_de"] else None
    if data and data <= atual["dados_de"]:
        return False  # o app já enviou algo mais novo
    with requests.Session() as sessao:
        obras = ligar(ler_backup(arquivo), sessao)
    gravar(obras, marca, data)
    return True


def nome_exibido(obra):
    """Manhwas e manhuas são mais conhecidos pelo título em inglês."""
    titulo = obra["title"]
    if obra["countryOfOrigin"] != "JP" and titulo["english"]:
        return titulo["english"]
    return titulo["romaji"]


def carregar():
    if not BIBLIOTECA.exists():
        raise FileNotFoundError("Biblioteca não encontrada. Rode: python src/biblioteca.py")
    return json.loads(BIBLIOTECA.read_text(encoding="utf-8"))["obras"]


if __name__ == "__main__":
    print("Backup lido." if atualizar() else "Nenhum backup novo.")
    obras = carregar()
    sem = [o for o in obras if not o["anilist"]]
    print(f"{len(obras)} obras, {sum(o['nota'] is not None for o in obras)} com nota, {len(sem)} sem ligação com a AniList")
    for o in sem:
        print(f"  {o['titulo'][:60]} (mais parecida: {o.get('mais_parecida')}, {o.get('semelhanca', 0)})")
