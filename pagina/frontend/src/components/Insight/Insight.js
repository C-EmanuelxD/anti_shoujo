import { useId, useState } from 'react'

import { buscarInsight } from '../../API/obrasApi'
import { ArrowClockwiseIcon, ArrowSquareOutIcon, ArticleIcon, BookOpenIcon, BooksIcon, SparkleIcon, StarIcon, ThumbsDownIcon, ThumbsUpIcon, WarningCircleIcon } from '../../utils/icones'
import { useMemoria } from '../../utils/memoria'
import { contar, maiuscula, traduzir } from '../../utils/textos'
import Janela from '../Janela/Janela'
import styles from './insight.module.css'

const porcento = valor => `${Math.round(valor * 100)}%`

function Secao({ icone: Icone, titulo, children }){
    return (
        <section className={styles.secao}>
            <h3 className={styles.titulo}><Icone size={20} aria-hidden="true"/>{titulo}</h3>
            {children}
        </section>
    )
}

function Pontos({ icone: Icone, titulo, lista }){
    if(lista.length === 0) return null
    return (
        <div>
            <h4 className={styles.subtitulo}>{titulo}</h4>
            <ul className={styles.pontos}>
                {lista.map(p => (
                    <li key={p.ponto} className={styles.ponto}>
                        <Icone size={16} weight="bold" aria-hidden="true"/>
                        <span>{p.ponto} <small className={styles.quantas}>({contar(p.quantas, "resenha", "resenhas")})</small></span>
                    </li>
                ))}
            </ul>
        </div>
    )
}

function OQueDizem({ ia, link }){
    if(ia.resenhas === 0){
        return <p>A AniList não tem resenhas desta obra, então não dá para dizer o que os leitores acham.</p>
    }
    const nada = ia.elogios.length + ia.criticas.length === 0
    return (
        <>
            {nada && <p>As resenhas não trazem elogios nem críticas claros.</p>}
            <div className={styles.lados}>
                <Pontos icone={ThumbsUpIcon} titulo="Elogiam" lista={ia.elogios}/>
                <Pontos icone={ThumbsDownIcon} titulo="Criticam" lista={ia.criticas}/>
            </div>
            <p className={styles.fonte}>
                Resumo de {contar(ia.resenhas, "resenha", "resenhas")} da AniList, que pode não representar todos os leitores.
                {link && <> <a href={link} target="_blank" rel="noreferrer" className={styles.link}>Ler as resenhas<ArrowSquareOutIcon size={16} aria-hidden="true"/></a></>}
            </p>
        </>
    )
}

function Abandono({ leitores, largaram, comum }){
    const comparacao = largaram >= comum * 1.6 ? "mais que o comum" : largaram <= comum * 0.6 ? "menos que o comum" : "dentro do comum"
    return (
        <p>
            <strong className={styles.porcentagem}>{porcento(largaram)}</strong> de {contar(leitores, "leitor largou", "leitores largaram")}, {comparacao} (<strong>{porcento(comum)}</strong>).
        </p>
    )
}

function Historico({ favor, contra }){
    if(favor.length + contra.length === 0){
        return <p>Os temas desta obra não pesam claramente para nenhum lado nas suas notas.</p>
    }
    return (
        <ul className={styles.temas}>
            {[...favor, ...contra].map(t => (
                <li key={t.tema}>
                    <strong>{maiuscula(traduzir(t.tema))}</strong>: você amou {t.amou} e largou {t.largou}.
                </li>
            ))}
        </ul>
    )
}

function Conteudo({ dados, carregando, erro, aoBuscar }){
    if(carregando) return <p>Lendo sobre a obra. Leva uns 10 segundos.</p>
    const denovo = <button type="button" className="secundario" onClick={aoBuscar}><ArrowClockwiseIcon size={18} aria-hidden="true"/>Tentar de novo</button>
    if(erro) return <div className={styles.falha}><p role="alert">{erro}</p>{denovo}</div>
    if(!dados) return null
    const { ia, numeros, historico } = dados
    return (
        <div className={styles.conteudo}>
            {ia ? (
                <>
                    <Secao icone={ArticleIcon} titulo="Como é">
                        <p>{ia.como_e}</p>
                        <p>{ia.para_quem}</p>
                        {ia.atencao.length > 0 && (
                            <p className={styles.atencao}>
                                <WarningCircleIcon size={20} aria-hidden="true"/><span>Atenção: {ia.atencao.join("; ")}.</span>
                            </p>
                        )}
                    </Secao>
                    <Secao icone={StarIcon} titulo="O que dizem">
                        <OQueDizem ia={ia} link={dados.link_resenhas}/>
                    </Secao>
                </>
            ) : <div className={styles.falha}><p>O Gemini não respondeu agora.</p>{denovo}</div>}
            <div className={styles.lados}>
                {numeros && (
                    <Secao icone={BookOpenIcon} titulo="Quem começa, continua?">
                        <Abandono {...numeros}/>
                    </Secao>
                )}
                <Secao icone={BooksIcon} titulo="No seu histórico">
                    <Historico {...historico}/>
                </Secao>
            </div>
        </div>
    )
}

/**
 * Só busca quando a pessoa pede: cada insight novo gasta a cota do Gemini.
 * Abre numa janela; com `embutido`, no próprio lugar (para quem já está numa janela).
 * `capa` é opcional: a url da imagem para o topo da janela.
 */
function Insight({ id, nome, embutido = false, descritoPor, capa }){
    // O pedido em andamento também fica guardado: sair da tela e voltar não faz outro.
    const [guardados, setGuardados] = useMemoria("_insights", {})
    const [aberto, setAberto] = useState(false)
    const painel = useId()
    const { dados, carregando = false, erro = "" } = guardados[id] || {}
    const guardar = novos => setGuardados(g => ({...g, [id]: {...g[id], ...novos}}))

    async function buscar(){
        guardar({carregando: true, erro: ""})
        const r = await buscarInsight(id)
        guardar(r.erro ? {carregando: false, erro: r.erro} : {carregando: false, dados: r})
    }

    function abrir(){
        setAberto(true)
        if(!dados?.ia && !carregando) buscar()
    }

    const conteudo = (
        <div aria-live="polite"><Conteudo dados={dados} carregando={carregando} erro={erro} aoBuscar={buscar}/></div>
    )

    return (
        <>
            <button type="button" className={`secundario ${embutido ? styles.alternar : ""}`} onClick={embutido && aberto ? () => setAberto(false) : abrir}
                aria-expanded={embutido ? aberto : undefined} aria-controls={embutido ? painel : undefined}
                aria-haspopup={embutido ? undefined : "dialog"} aria-describedby={descritoPor}>
                <SparkleIcon size={20} aria-hidden="true"/>
                {embutido && aberto ? "Fechar insight" : "Insight de IA"}
            </button>
            {embutido && <div id={painel} className={styles.painel} hidden={!aberto}>{conteudo}</div>}
            {!embutido && aberto && <Janela titulo={nome} capa={capa} aoFechar={() => setAberto(false)}>{conteudo}</Janela>}
        </>
    )
}

export default Insight
