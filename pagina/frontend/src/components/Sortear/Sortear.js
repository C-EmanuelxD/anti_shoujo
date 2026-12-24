import { useCallback, useEffect, useRef, useState } from 'react'
import { toast } from 'react-toastify'

import { sortearObras } from '../../API/obrasApi'
import {
    ArrowClockwiseIcon, ArrowCounterClockwiseIcon, CaretLeftIcon, CaretRightIcon, DiceFiveIcon, SlidersHorizontalIcon,
    WarningCircleIcon
} from '../../utils/icones'
import { useGuardadas, useMemoria } from '../../utils/memoria'
import { contar, enumerar, maiuscula, numero, traduzir } from '../../utils/textos'
import CartaoObra from '../CartaoObra/CartaoObra'
import Esqueletos from '../Esqueletos/Esqueletos'
import EstadoVazio from '../EstadoVazio/EstadoVazio'
import Ocultar from '../Ocultar/Ocultar'
import Tela from '../Tela/Tela'
import styles from './sortear.module.css'

const REFERENCIA = "nota da AniList"
const MAXIMO_SORTEIOS = 11
const FILTROS = {modo: "novas", tipo: "", genero: "", surpresa: 0.4, femininas: true, tags: true}

/** O que o leitor de tela diz do controle deslizante. */
function variacao(valor){
    if(valor === 0) return "Só meu gosto"
    if(valor === 1) return "Surpresa total"
    return `${Math.round(valor * 100)}% de surpresa`
}

/** Uma referência só: quem lê diz mais do que ter temas parecidos. */
function Motivo({ obra }){
    const { pontos_fortes, parecida_com, lida_com } = obra.motivo
    return (
        <div className={styles.motivo}>
            <p className={styles.lembrada}>
                {lida_com ? <>Quem lê <b>{lida_com}</b> costuma ler esta.</> : <>Lembra <b>{parecida_com}</b>.</>}
            </p>
            {pontos_fortes.length > 0 && <p>Combina com você por {enumerar(pontos_fortes.map(traduzir))}.</p>}
            <p>Afinidade {obra.afinidade} de 100</p>
        </div>
    )
}

function Sortear(){
    const [filtros, setFiltros] = useMemoria("sortear.filtros", FILTROS)
    // Cada sorteio guarda os filtros com que foi feito.
    const [sorteios, setSorteios] = useMemoria("sortear.sorteios", [])
    const [posicao, setPosicao] = useMemoria("sortear.posicao", 0)
    const [vistas, setVistas] = useMemoria("sortear.vistas", [])
    const [ocupado, setOcupado] = useMemoria("_sortear.ocupado", false)
    const [erro, setErro] = useMemoria("_sortear.erro", "")
    const [filtrosAbertos, setFiltrosAbertos] = useState(false)
    // Qual sorteio acabou de chegar. Fica fora da memória: ao voltar para a tela, nenhum é novo.
    const [novo, setNovo] = useState(null)
    // A última carta virada: a seguinte espera por ela, mesmo que a imagem chegue antes.
    const [virada, setVirada] = useState({})
    const aoVirar = useCallback(i => setVirada(v => ({chave: novo, ate: v.chave === novo ? Math.max(v.ate, i) : i})), [novo])
    const { conferir } = useGuardadas()
    const resultados = useRef(null)

    const resposta = sorteios[posicao] || null
    const mudaram = Boolean(resposta) && Object.keys(FILTROS).some(f => filtros[f] !== resposta.filtros[f])
    const alterados = Object.keys(FILTROS).filter(f => filtros[f] !== FILTROS[f]).length
    const mudar = novos => setFiltros(atuais => ({...atuais, ...novos}))

    async function sortear(excluir = vistas){
        setOcupado(true)
        setErro("")
        const { femininas, tags, ...resto } = filtros
        const r = await sortearObras({
            ...resto,
            ocultar_femininas: femininas ? 1 : 0,
            filtrar_tags: tags ? 1 : 0,
            excluir: excluir.join(",")
        })
        setOcupado(false)
        if(r.erro){
            // Com um sorteio na tela, o erro não pode apagá-lo.
            if(resposta) toast.error(r.erro)
            else setErro(r.erro)
            return
        }
        // Sorteio que não achou nada não ocupa lugar no histórico.
        const chave = Date.now()
        const lista = [...sorteios.filter(s => s.obras.length > 0), {...r, filtros, chave}].slice(-MAXIMO_SORTEIOS)
        setSorteios(lista)
        setPosicao(lista.length - 1)
        setNovo(chave)
        setVistas([...excluir, ...r.obras.map(obra => obra.id)])
        conferir(r.obras)
    }

    function enviar(e){
        e.preventDefault()
        if(ocupado) return
        // No celular, os filtros abertos esconderiam o resultado.
        setFiltrosAbertos(false)
        sortear()
    }

    /** O botão some ao ser usado; o foco vai para onde o resultado aparece. */
    function sortearDaqui(excluir){
        resultados.current.focus({preventScroll: true})
        sortear(excluir)
    }

    function sortearDoFim(){
        if(ocupado) return
        resultados.current.scrollIntoView()
        sortear()
    }

    // Só sorteia sozinho na primeira visita. Ao voltar, o sorteio guardado continua na tela;
    // a referência evita a repetição do StrictMode.
    const iniciou = useRef(false)
    useEffect(() => {
        if(!iniciou.current && !resposta && !ocupado){
            iniciou.current = true
            sortear()
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])

    function resultado(){
        if(erro){
            return (
                <EstadoVazio tipo="duvida" titulo={<><WarningCircleIcon className={styles.icone_erro} size={22} aria-hidden="true"/> O sorteio não funcionou</>}>
                    <p>{erro}</p>
                    <button type="button" className="secundario" onClick={() => sortearDaqui()}>
                        <ArrowClockwiseIcon size={20} aria-hidden="true"/>Tentar de novo
                    </button>
                </EstadoVazio>
            )
        }
        if(!resposta) return <Esqueletos quantos={3} motivo/>
        if(resposta.total === 0){
            return (
                <EstadoVazio tipo="duvida" titulo="Nenhuma obra passa por esses filtros">
                    Troque o gênero ou o tipo, ou desmarque uma das opções, e sorteie de novo.
                </EstadoVazio>
            )
        }
        if(resposta.obras.length === 0){
            return (
                <EstadoVazio tipo="duvida" titulo="Você já viu todas com esses filtros">
                    <button type="button" className="secundario" onClick={() => sortearDaqui([])}>
                        <ArrowCounterClockwiseIcon size={20} aria-hidden="true"/>Recomeçar o sorteio
                    </button>
                </EstadoVazio>
            )
        }
        return (
            <>
                <div className="cartoes">
                    {resposta.obras.map((obra, i) => (
                        <CartaoObra key={`${resposta.chave}-${obra.id}`} obra={obra} ordem={i} novo={resposta.chave === novo}
                            liberada={i === 0 || (virada.chave === novo && virada.ate >= i - 1)} aoVirar={aoVirar}><Motivo obra={obra}/></CartaoObra>
                    ))}
                </div>
                <button type="button" className={`principal ${styles.do_fim}`} onClick={sortearDoFim} aria-disabled={ocupado}>
                    <DiceFiveIcon size={22} aria-hidden="true"/>Sortear outras
                </button>
            </>
        )
    }

    /** aria-disabled em vez de disabled: quem usa o teclado não perde o foco ao chegar no fim. */
    function passar(conteudo, nome, destino){
        const pode = !ocupado && Boolean(sorteios[destino])
        function ir(){
            if(!pode) return
            setNovo(null)
            setPosicao(destino)
        }
        return (
            <button type="button" className={`secundario ${styles.passo}`} aria-label={nome} aria-disabled={!pode}
                onClick={ir}>{conteudo}</button>
        )
    }

    const situacao = (
        <div className={styles.situacao}>
            <p role="status" className={`${styles.status} ${mudaram && !ocupado ? "desatualizado" : ""}`}>
                {ocupado ? "Sorteando…" : mudaram ? "Os filtros mudaram. Sorteie para aplicar."
                    : resposta?.obras.length > 0 && `${contar(resposta.obras.length, "obra sorteada", "obras sorteadas")} entre ${numero(resposta.restantes)}`}
            </p>
            {sorteios.length > 1 && (
                <div className={styles.passar}>
                    {passar(<><CaretLeftIcon size={18} aria-hidden="true"/>Anterior</>, "Sorteio anterior", posicao - 1)}
                    {passar(<>Próximo<CaretRightIcon size={18} aria-hidden="true"/></>, "Próximo sorteio", posicao + 1)}
                </div>
            )}
        </div>
    )

    return (
        <Tela titulo="Sortear" acao={situacao}>
            <form className={styles.controles} onSubmit={enviar}>
                <button type="button" className={`secundario ${styles.abrir_filtros}`} aria-expanded={filtrosAbertos}
                    aria-controls="filtros_sorteio" onClick={() => setFiltrosAbertos(!filtrosAbertos)}>
                    <SlidersHorizontalIcon size={20} aria-hidden="true"/>{alterados > 0 ? `Filtros (${alterados})` : "Filtros"}
                </button>
                <div id="filtros_sorteio" className={`${styles.filtros} ${filtrosAbertos ? styles.abertos : ""}`}>
                    <select className="campo" name="modo" autoComplete="off" aria-label="Sortear entre" value={filtros.modo}
                        onChange={e => mudar({modo: e.target.value, genero: ""})}>
                        <option value="novas">Obras novas para mim</option>
                        <option value="a_ler">Minha lista “Ler”</option>
                    </select>
                    <select className="campo" name="tipo" autoComplete="off" aria-label="Tipo" value={filtros.tipo}
                        onChange={e => mudar({tipo: e.target.value})}>
                        <option value="">Todos os tipos</option>
                        <option value="manga">Mangá (Japão)</option>
                        <option value="manhwa">Manhwa (Coreia)</option>
                        <option value="manhua">Manhua (China)</option>
                    </select>
                    <select className="campo" name="genero" autoComplete="off" aria-label="Gênero" value={filtros.genero}
                        onChange={e => mudar({genero: e.target.value})}>
                        <option value="">Todos os gêneros</option>
                        {(resposta?.generos || []).map(g => <option key={g} value={g}>{maiuscula(traduzir(g))}</option>)}
                    </select>
                    <label className={styles.variar}>
                        <span>Meu gosto</span>
                        <input type="range" name="surpresa" min="0" max="1" step="0.1" value={filtros.surpresa}
                            aria-label="O quanto variar, do meu gosto até surpresa" aria-valuetext={variacao(filtros.surpresa)}
                            onChange={e => mudar({surpresa: Number(e.target.value)})}/>
                        <span>Surpresa</span>
                    </label>
                    <div className={styles.ocultar}>
                        <Ocultar femininas={filtros.femininas} tags={filtros.tags} aoMudar={mudar}/>
                    </div>
                </div>
                <button type="submit" className={`principal ${styles.sortear}`} aria-disabled={ocupado}>
                    <DiceFiveIcon size={22} aria-hidden="true"/>{ocupado ? "Sorteando…" : "Sortear"}
                </button>
            </form>
            {resposta?.criterio === REFERENCIA && (
                <p className={styles.aviso}>
                    <WarningCircleIcon size={20} aria-hidden="true"/>
                    Seu perfil não superou a nota média da AniList, então ela está sendo usada.
                </p>
            )}
            <section ref={resultados} tabIndex={-1} className={`${styles.resultado} ${resposta ? styles.com_sorteio : ""}`} aria-label="Obras sorteadas" aria-busy={ocupado}>
                {resultado()}
            </section>
        </Tela>
    )
}

export default Sortear
