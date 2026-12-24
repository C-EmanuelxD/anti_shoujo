"""Peças do modelo usadas tanto no treino quanto na previsão."""
import hashlib
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from monta_dataset import gravacao_segura

RAIZ = Path(__file__).resolve().parent.parent
PASTA_MODELOS = RAIZ / "modelos"
ARQUIVO_MODELO = PASTA_MODELOS / "classificador.joblib"
CACHE_EMBEDDINGS = RAIZ / "data" / "cache" / "embeddings.npz"
NOME_EMBEDDER = "intfloat/multilingual-e5-small"

_embedder = None


def gerar_embeddings(textos):
    """Vetores multilíngues: frases parecidas em PT e EN ficam próximas."""
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(NOME_EMBEDDER, device="cpu")
    # O e5 foi treinado com este prefixo.
    return _embedder.encode(
        [f"query: {t}" for t in textos], batch_size=32,
        normalize_embeddings=True, show_progress_bar=False,
    )


def embeddings_com_cache(textos):
    """Para textos que se repetem, no treino e no sorteio: não recalcula a cada execução."""
    chaves = [hashlib.md5(t.encode()).hexdigest() for t in textos]
    cache = {}
    if CACHE_EMBEDDINGS.exists():
        with np.load(CACHE_EMBEDDINGS) as d:  # aberto, o Windows não deixaria trocá-lo
            cache = dict(zip(d["chaves"].tolist(), d["vetores"]))
    faltam = {c: t for c, t in zip(chaves, textos) if c not in cache}
    itens = list(faltam.items())
    for i in range(0, len(itens), 1024):
        bloco = itens[i:i + 1024]
        cache.update(zip([c for c, _ in bloco], gerar_embeddings([t for _, t in bloco])))
        with gravacao_segura(CACHE_EMBEDDINGS) as tmp:
            np.savez(tmp, chaves=np.array(list(cache)), vetores=np.stack(list(cache.values())))
        print(f"  embeddings: {min(i + 1024, len(itens))}/{len(itens)}", flush=True)
    return np.stack([cache[c] for c in chaves])


def _sigmoide(z):
    return 1 / (1 + np.exp(-z))


class Classificador:
    """Regressão logística sobre TF-IDF, embeddings ou a soma dos dois.

    Os pesos vêm de fora e equilibram as classes: a probabilidade supõe 50%
    de chance antes de ler o texto. A calibração (Platt) usa previsões fora
    da amostra.
    """

    def __init__(self, tipo, C_tfidf=1.0, C_emb=10.0):
        self.tipo, self.C_tfidf, self.C_emb = tipo, C_tfidf, C_emb

    def _ajustar(self, textos, E, y, peso):
        partes = {}
        if self.tipo in ("tfidf", "combinado"):
            vet = TfidfVectorizer(min_df=3, ngram_range=(1, 2), sublinear_tf=True,
                                  max_features=60000, dtype=np.float32)
            lr = LogisticRegression(C=self.C_tfidf, max_iter=2000)
            partes["tfidf"] = (vet, lr.fit(vet.fit_transform(textos), y, sample_weight=peso))
        if self.tipo in ("embeddings", "combinado"):
            lr = LogisticRegression(C=self.C_emb, max_iter=2000)
            partes["emb"] = lr.fit(E, y, sample_weight=peso)
        return partes

    def _pontuar(self, partes, textos, E):
        z = np.zeros(len(textos))
        if "tfidf" in partes:
            vet, lr = partes["tfidf"]
            z += lr.decision_function(vet.transform(textos))
        if "emb" in partes:
            z += partes["emb"].decision_function(E)
        return z

    def fit(self, textos, E, y, grupos, peso, peso_calibracao):
        textos, y = np.asarray(textos, dtype=object), np.asarray(y)
        peso = np.asarray(peso)
        fora = np.zeros(len(y))
        for a, b in GroupKFold(5).split(textos, y, grupos):
            fora[b] = self._pontuar(self._ajustar(textos[a], E[a], y[a], peso[a]), textos[b], E[b])
        platt = LogisticRegression().fit(fora[:, None], y, sample_weight=peso_calibracao)
        self.a_, self.b_ = float(platt.coef_[0, 0]), float(platt.intercept_[0])
        self.partes_ = self._ajustar(textos, E, y, peso)
        return self

    def prob(self, textos, E):
        return _sigmoide(self.a_ * self._pontuar(self.partes_, textos, E) + self.b_)
