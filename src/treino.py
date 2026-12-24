"""Treina, escolhe na validação, avalia uma vez no teste e salva o modelo."""
import json
from importlib.metadata import version

import joblib
import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.metrics import brier_score_loss, f1_score, recall_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.utils.class_weight import compute_sample_weight

from modelo import ARQUIVO_MODELO, NOME_EMBEDDER, PASTA_MODELOS, Classificador, embeddings_com_cache
from pre_proc import DATASET, ler_jsonl

PRECISAO_ALVO = 0.85  # exigida para sair da faixa "incerto"
PESO_MAXIMO_PAIS = 6
CODIGOS_PAIS = {"ja": "JP", "ko": "KR", "zh": "CN", "zh-hk": "CN", "TW": "CN", "HK": "CN"}


def metricas(y, p):
    y, p = np.asarray(y), np.asarray(p)
    if len(set(y)) < 2:
        return {"n": len(y)}
    peso = compute_sample_weight("balanced", y)
    prev = p >= 0.5
    return {
        "n": len(y),
        "n_masculino": int((y == 0).sum()),
        "auc": round(roc_auc_score(y, p), 3),
        "acc_balanceada": round((recall_score(y, prev) + recall_score(y, prev, pos_label=0)) / 2, 3),
        "f1_macro": round(f1_score(y, prev, average="macro"), 3),
        "brier": round(brier_score_loss(y, p, sample_weight=peso), 3),
        "recall_masculino": round(recall_score(y, prev, pos_label=0), 3),
    }


def por_grupo(df, p, alvo="publico_feminino"):
    p = pd.Series(p, index=df.index)
    filtros = {"en": df.idioma == "en", "pt": df.idioma == "pt"}
    if alvo == "publico_feminino":
        for i in ("en", "pt"):
            for v, nome in ((1, "fem"), (0, "masc")):
                filtros[f"{i}_protagonista_{nome}"] = (df.idioma == i) & (df.protagonista_feminina == v)
    return {k: metricas(df[alvo][m], p[m]) for k, m in filtros.items() if m.sum() >= 20}


def pesos(df, alvo="publico_feminino", por_protagonista=False):
    """Faz as duas classes pesarem igual dentro de cada idioma.

    Sem isso o modelo usa o idioma como atalho, pois a coleta em inglês tem
    mais obras femininas e a em português, mais masculinas.

    `por_protagonista` também equilibra dentro de cada tipo de protagonista:
    "a protagonista é mulher" deixa de bastar para concluir "é para mulheres".

    Para o público, também equilibra dentro de cada país: quase todo manhwa com
    demografia é para mulheres, e "parece manhwa" não pode virar atalho.
    """
    w = pd.Series(1.0, index=df.index)
    if por_protagonista:
        estrato = [df.idioma, df.protagonista_feminina.fillna(-1)]
        n = df.groupby([*estrato, df[alvo]])["texto"].transform("size")
        w = (df.groupby(estrato)["texto"].transform("size") / (2 * n)).clip(upper=5)
    if alvo == "publico_feminino" and "pais" in df:
        pais = df.pais.replace(CODIGOS_PAIS).fillna("JP")
        total, classe = (w.groupby(k).transform("sum") for k in (pais, [pais, df[alvo]]))
        w = w * (total / (2 * classe)).clip(upper=PESO_MAXIMO_PAIS)
    # O limite acima e os estratos podem desequilibrar o total: reajusta.
    por_idioma = df.groupby("idioma")["texto"].transform("size")
    return (w * por_idioma / (2 * w.groupby([df.idioma, df[alvo]]).transform("sum"))).to_numpy()


def escolher_limites(y, p, alvo=PRECISAO_ALVO, w=None):
    """Menor faixa "incerto" em que os dois vereditos atingem a precisão-alvo."""
    y, p = np.asarray(y), np.asarray(p)
    w = compute_sample_weight("balanced", y) if w is None else w

    def precisao(mascara, classe):
        return w[mascara & (y == classe)].sum() / max(w[mascara].sum(), 1e-9)

    alto = next((t for t in np.arange(0.5, 0.96, 0.01) if precisao(p >= t, 1) >= alvo), 0.95)
    baixo = next((t for t in np.arange(0.5, 0.04, -0.01) if precisao(p <= t, 0) >= alvo), 0.05)
    return round(float(baixo), 2), round(float(alto), 2)


def calibracao(y, p):
    d = pd.DataFrame({"y": np.asarray(y), "p": p, "w": compute_sample_weight("balanced", y)})
    faixas = d.groupby(pd.cut(d.p, np.linspace(0, 1, 6)), observed=True)
    return [{"faixa": str(f), "n": len(g), "previsto": round(np.average(g.p, weights=g.w), 2),
             "real": round(np.average(g.y, weights=g.w), 2)} for f, g in faixas]


def vereditos(y, p, limites):
    y, p = np.asarray(y), np.asarray(p)
    masc, fem = p <= limites[0], p >= limites[1]
    return {
        "incerto": round(float((~masc & ~fem).mean()), 3),
        "masculinas_aceitas": round(float(masc[y == 0].mean()), 3),
        "masculinas_rejeitadas": round(float(fem[y == 0].mean()), 3),
        "femininas_que_passam": round(float(masc[y == 1].mean()), 3),
    }


def main():
    df = pd.DataFrame(ler_jsonl(DATASET))
    E = embeddings_com_cache(df.texto.tolist())
    te = (df.divisao == "teste").to_numpy()
    tr = ~te  # a validação é cruzada: usa todos os casos difíceis disponíveis
    en = (df.idioma == "en").to_numpy()

    def treinar(nome, mascara, alvo="publico_feminino"):
        tipo, *extra = nome.split("+")
        d = df[mascara]
        return Classificador(tipo).fit(
            d.texto, E[mascara], d[alvo].astype(int), d.grupo,
            pesos(d, alvo, "pesos" in extra), pesos(d, alvo))

    # 1. Compara candidatos por validação cruzada, sem tocar no teste.
    candidatos = [t + p for t in ("tfidf", "embeddings", "combinado") for p in ("", "+pesos")]
    indices = np.flatnonzero(tr)
    dobras = [(indices[a], indices[b])
              for a, b in GroupKFold(5).split(indices, groups=df.grupo[tr])]

    def prever_dobra(nome, a, b):
        mascara = np.zeros(len(df), dtype=bool)
        mascara[a] = True
        return treinar(nome, mascara).prob(df.texto.iloc[b], E[b])

    tarefas = [(n, a, b) for n in candidatos for a, b in dobras]
    resultados = Parallel(n_jobs=4)(delayed(prever_dobra)(*t) for t in tarefas)
    fora = {n: np.zeros(len(df)) for n in candidatos}
    for (n, _, b), p in zip(tarefas, resultados):
        fora[n][b] = p
    comparacao = {n: por_grupo(df[tr], fora[n][tr]) for n in candidatos}

    # Critério: média entre geral (EN, PT) e o caso difícil (protagonista mulher).
    def nota(r):
        return np.mean([r["en"]["auc"], r["pt"]["auc"],
                        r["en_protagonista_fem"]["auc"], r["pt_protagonista_fem"]["auc"]])
    for n, r in comparacao.items():
        print(f"{n:18s} nota {nota(r):.3f}", {k: v.get("auc") for k, v in r.items()}, flush=True)
    escolhido = max(comparacao, key=lambda k: nota(comparacao[k]))
    print("Escolhido:", escolhido)
    p_va, y_va = fora[escolhido][tr], df.publico_feminino[tr]
    limites = escolher_limites(y_va, p_va)
    vereditos_va = {i: vereditos(y_va[m], p_va[m.to_numpy()], limites)
                    for i in ("en", "pt") if (m := df.idioma[tr] == i).any()}
    publico = treinar(escolhido, tr)

    tem = df.protagonista_feminina.notna().to_numpy()
    protagonista = treinar(escolhido.split("+")[0], tr & tem, "protagonista_feminina")

    # 2. Teste: usado uma única vez, depois de todas as escolhas.
    p_te, y_te = publico.prob(df.texto[te], E[te]), df.publico_feminino[te]
    base = treinar("tfidf", tr & en).prob(df.texto[te], E[te])
    rel = {
        "escolhido": escolhido, "limites": limites, "validacao": comparacao,
        "validacao_vereditos": vereditos_va,
        "teste": por_grupo(df[te], p_te),
        "teste_baseline_tfidf_en": por_grupo(df[te], base),
        "teste_vereditos": {
            i: vereditos(y_te[m], p_te[m.to_numpy()], limites)
            for i, m in {
                "en": df.idioma[te] == "en", "pt": df.idioma[te] == "pt",
                "protagonista_fem": df.protagonista_feminina[te] == 1,
                "protagonista_masc": df.protagonista_feminina[te] == 0,
            }.items()},
        "teste_calibracao": calibracao(y_te, p_te),
        "teste_por_pais": {k: {**metricas(y_te[m], p_te[m.to_numpy()]), **vereditos(y_te[m], p_te[m.to_numpy()], limites)}
                           for k in ("JP", "KR", "CN")
                           if (m := df.pais[te].replace(CODIGOS_PAIS) == k).sum() >= 20},
        "teste_por_formato": {k: metricas(y_te[m], p_te[m.to_numpy()]) for k in ("MANGA", "NOVEL", "ONE_SHOT")
                              if (m := df.formato[te] == k).sum() >= 20},
        "teste_protagonista": por_grupo(
            df[te & tem], protagonista.prob(df.texto[te & tem], E[te & tem]), "protagonista_feminina"),
        "versoes": {p: version(p) for p in ("scikit-learn", "sentence-transformers", "torch")},
    }
    vet, lr = treinar("tfidf", tr & en).partes_["tfidf"]
    nomes, ordem = vet.get_feature_names_out(), lr.coef_[0].argsort()
    rel["palavras_masculino"] = nomes[ordem[:40]].tolist()
    rel["palavras_feminino"] = nomes[ordem[-40:][::-1]].tolist()

    PASTA_MODELOS.mkdir(exist_ok=True)
    joblib.dump({"publico": publico, "protagonista": protagonista, "limites": limites,
                 "embedder": NOME_EMBEDDER}, ARQUIVO_MODELO, compress=3)
    (PASTA_MODELOS / "metricas.json").write_text(
        json.dumps(rel, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in rel.items() if k != "validacao"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
