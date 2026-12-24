"""Lê o backup do Mihon (.tachibk: protobuf compactado com gzip).

Só obras e categorias são lidas. O arquivo também guarda preferências do app
e das fontes, que podem conter dados de login: esses campos são ignorados.
"""
import gzip
import struct
from collections import defaultdict
from pathlib import Path

PASTA_MIHON = Path(__file__).resolve().parent.parent / "mihon_data"

NOTAS = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
CATEGORIA_LARGADAS = "droped hard"
CATEGORIA_A_LER = "a ler"
NOTA_LARGADA = 0
RASTREADOR_ANILIST = 2

# Números dos campos no formato de backup do Mihon.
_OBRAS, _CATEGORIAS = 1, 2


def _varint(dados, i):
    valor = desloc = 0
    while True:
        byte = dados[i]
        i += 1
        valor |= (byte & 127) << desloc
        if byte < 128:
            return valor, i
        desloc += 7


def ler_campos(dados, somente=None):
    """Decodifica uma mensagem protobuf em {número do campo: [valores]}."""
    i, campos = 0, defaultdict(list)
    while i < len(dados):
        chave, i = _varint(dados, i)
        campo, tipo = chave >> 3, chave & 7
        if tipo == 0:
            valor, i = _varint(dados, i)
        elif tipo == 2:
            tamanho, i = _varint(dados, i)
            valor, i = dados[i:i + tamanho], i + tamanho
        elif tipo == 5:
            valor, i = struct.unpack("<f", dados[i:i + 4])[0], i + 4
        elif tipo == 1:
            valor, i = dados[i:i + 8], i + 8
        else:
            raise ValueError(f"Backup em formato inesperado (tipo {tipo})")
        if i > len(dados):
            raise ValueError("Backup incompleto")
        if somente is None or campo in somente:
            campos[campo].append(valor)
    return campos


def _inteiros(valores):
    """Listas de números podem vir soltas ou empacotadas."""
    saida = []
    for v in valores:
        if isinstance(v, int):
            saida.append(v)
            continue
        i = 0
        while i < len(v):
            n, i = _varint(v, i)
            saida.append(n)
    return saida


def nota_das_categorias(categorias):
    """"droped hard" é sempre a pior nota, mesmo que haja uma letra."""
    if CATEGORIA_LARGADAS in categorias:
        return NOTA_LARGADA
    return max((NOTAS[c] for c in categorias if c in NOTAS), default=None)


def _obra(dados, nomes_categorias):
    c = ler_campos(dados)

    def texto(n):
        return c[n][0].decode("utf-8") if c[n] else ""

    categorias = [nomes_categorias[k] for k in _inteiros(c[17]) if k in nomes_categorias]
    id_anilist = None
    for bruto in c[18]:
        r = ler_campos(bruto)
        if r[1] and r[1][0] == RASTREADOR_ANILIST:
            id_anilist = (r[100] or r[3] or [None])[0] or None
    capitulos = [ler_campos(x, {4}) for x in c[16]]
    return {
        "titulo": texto(3).strip(),
        "descricao": texto(6),
        "generos": [g.decode("utf-8") for g in c[7]],
        "categorias": categorias,
        "nota": nota_das_categorias(categorias),
        "na_biblioteca": not c[100] or bool(c[100][0]),
        "id_anilist": id_anilist,
        "capitulos_lidos": sum(bool(x[4] and x[4][0]) for x in capitulos),
    }


def backup_mais_recente(pasta=PASTA_MIHON):
    arquivos = sorted(Path(pasta).glob("*.tachibk"), key=lambda a: a.stat().st_mtime)
    if not arquivos:
        raise FileNotFoundError(f"Nenhum backup .tachibk em {pasta}")
    return arquivos[-1]


def ler_backup(caminho):
    dados = Path(caminho).read_bytes()
    if dados[:2] == b"\x1f\x8b":
        dados = gzip.decompress(dados)
    raiz = ler_campos(dados, {_OBRAS, _CATEGORIAS})
    categorias = {}
    for bruto in raiz[_CATEGORIAS]:
        c = ler_campos(bruto)
        categorias[(c[2] or [0])[0]] = c[1][0].decode("utf-8").strip()
    return [_obra(o, categorias) for o in raiz[_OBRAS]]
