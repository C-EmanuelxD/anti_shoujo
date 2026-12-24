import { useRef } from 'react'

import { listarObras } from '../../API/obrasApi'
import { avisarComDesfazer } from '../../utils/avisos'
import { useGuardadas, useMemoria } from '../../utils/memoria'
import { CaretDownIcon, EyeSlashIcon, FunnelSimpleIcon, GenderFemaleIcon, TrashIcon, WarningCircleIcon } from '../../utils/icones'
import { contar, enumerar, traduzir } from '../../utils/textos'
import CartaoObra from '../CartaoObra/CartaoObra'
import Esqueletos from '../Esqueletos/Esqueletos'
import EstadoVazio from '../EstadoVazio/EstadoVazio'
import Ocultar from '../Ocultar/Ocultar'
import Tela from '../Tela/Tela'
import styles from "./filtro.module.css"

const MAXIMO = 50
const MAXIMO_ESQUELETOS = 4

const separar = texto => [...new Set(texto.split("\n").map(n => n.trim()).filter(Boolean))]

/** Nomes da lista que ficaram sem resposta, e o que fazer com eles. */
function Aviso({ titulo, nomes, children }){
    return (
        <div className={styles.aviso}>
            <WarningCircleIcon size={22} aria-hidden="true"/>
            <div>
                <p><strong>{titulo}:</strong> {enumerar(nomes)}</p>
                <p className={styles.dica}>{children}</p>
            </div>
        </div>
    )
}

function Filtro(){
    const [nomes, setNomes] = useMemoria("filtro.nomes", "")
    const [resposta, setResposta] = useMemoria("filtro.resposta", null)
    const [ocultar, setOcultar] = useMemoria("filtro.ocultar", {femininas: true, tags: true})
    const [carregando, setCarregando] = useMemoria("_filtro.carregando", false)
    const [erro, setErro] = useMemoria("_filtro.erro", "")
    const [buscados, setBuscados] = useMemoria("filtro.buscados", "")
    const { conferir } = useGuardadas()
    const campo = useRef(null)

    const total = separar(nomes).length
    const mudou = Boolean(resposta) && separar(nomes).join("\n") !== buscados

    function recusar(mensagem){
        setErro(mensagem)
        campo.current.focus()
    }

    function motivos(obra){
        const lista = []
        if(ocultar.femininas && obra.veredito === "feminino"){
            const fonte = obra.origem_veredito === "leitores" ? "por quem lê" : "pela sinopse"
            lista.push({
                tipo: "publico",
                texto: obra.demografia.length > 0 ? `Voltada a mulheres (${enumerar(obra.demografia)})` : `Voltada a mulheres, ${fonte}`
            })
        }
        if(ocultar.tags && obra.tags_filtradas.length > 0){
            lista.push({tipo: "tags", texto: `Tags do seu filtro: ${enumerar(obra.tags_filtradas.map(traduzir))}`})
        }
        return lista
    }

    const obras = resposta ? resposta.obras.map(obra => ({obra, motivos: motivos(obra)})) : []
    const visiveis = obras.filter(o => o.motivos.length === 0)
    const ocultas = obras.filter(o => o.motivos.length > 0)

    async function filtrar(e){
        e.preventDefault()
        setErro("")
        if(total === 0){
            recusar("Escreva pelo menos um nome.")
            return
        }
        if(total > MAXIMO){
            recusar(`São ${total} nomes. Envie até ${MAXIMO} por vez.`)
            return
        }
        setCarregando(true)
        const r = await listarObras(nomes)
        setCarregando(false)
        if(r.status){
            conferir(r.obras)
            setBuscados(separar(nomes).join("\n"))
            setResposta(r)
        }else{
            setErro(r.erro || "A busca não funcionou. Tente de novo em um minuto.")
        }
    }

    function limpar(){
        const antes = {nomes, resposta, buscados}
        setNomes("")
        setResposta(null)
        setErro("")
        avisarComDesfazer("Lista apagada.", () => {
            // O que foi digitado depois de limpar continua, no fim da lista.
            setNomes(atuais => atuais.trim() ? `${antes.nomes}\n${atuais}` : antes.nomes)
            setResposta(atual => atual || antes.resposta)
            setBuscados(atual => atual || antes.buscados)
        })
        setBuscados("")
        // O botão some ao ser usado.
        campo.current.focus()
    }

    function resultado(){
        if(!resposta && !carregando){
            return (
                <EstadoVazio tipo="inicio" titulo="Cole sua lista de obras">
                    Cada uma é procurada na AniList, e você vê se é voltada a homens ou a mulheres.
                </EstadoVazio>
            )
        }
        return (
            <>
                <div className={styles.topo}>
                    <h2 role="status">
                        {carregando ? `Procurando ${contar(total, "obra", "obras")}…` : contar(visiveis.length, "obra para ler", "obras para ler")}
                    </h2>
                    {resposta && <Ocultar {...ocultar} aoMudar={novos => setOcultar(atuais => ({...atuais, ...novos}))}/>}
                </div>
                {resposta
                    ? <div className={`${styles.lista} ${carregando ? styles.antigo : ""}`} aria-busy={carregando}>{lista()}</div>
                    : <Esqueletos quantos={Math.min(total, MAXIMO_ESQUELETOS)}/>}
            </>
        )
    }

    function lista(){
        return (
            <>
                {mudou && !carregando && <p className="desatualizado">A lista mudou. Filtre de novo para atualizar.</p>}
                {resposta.nao_encontradas.length > 0 &&
                    <Aviso titulo="Não encontradas na AniList" nomes={resposta.nao_encontradas}>
                        Confira a escrita ou tente o título original.
                    </Aviso>}
                {resposta.falhas.length > 0 &&
                    <Aviso titulo="A busca falhou" nomes={resposta.falhas}>Filtre de novo em um minuto.</Aviso>}

                {visiveis.length > 0 &&
                    <div className="cartoes">{visiveis.map(({ obra }) => <CartaoObra key={obra.id} obra={obra}/>)}</div>}

                {ocultas.length > 0 && (
                    <details className={styles.ocultas} open={visiveis.length === 0}>
                        <summary className={styles.resumo}>
                            <EyeSlashIcon size={20} aria-hidden="true"/>
                            <span>{contar(ocultas.length, "obra oculta", "obras ocultas")}: ver quais e por quê</span>
                            <CaretDownIcon className={styles.seta} size={18} aria-hidden="true"/>
                        </summary>
                        <ul className={styles.linhas}>
                            {ocultas.map(({ obra, motivos }) => (
                                <li key={obra.id} className={styles.linha}>
                                    <a className={styles.nome} href={obra.link_obra} target="_blank" rel="noreferrer">{obra.nome}</a>
                                    <div className={styles.motivos}>
                                        {motivos.map(({ tipo, texto }) => (
                                            <p key={tipo} className={styles.motivo}>
                                                {tipo === "publico"
                                                    ? <GenderFemaleIcon className={styles.feminino} size={18} aria-hidden="true"/>
                                                    : <FunnelSimpleIcon size={18} aria-hidden="true"/>}
                                                <span>{texto}</span>
                                            </p>
                                        ))}
                                    </div>
                                </li>
                            ))}
                        </ul>
                    </details>
                )}
            </>
        )
    }

    return (
        <Tela titulo="Filtrar obras">
            <div className={styles.colunas}>
                <form className={styles.entrada} onSubmit={filtrar}>
                    <label className="rotulo">
                        Nomes, um por linha
                        <textarea ref={campo} className="campo" name="nomes" autoComplete="off" spellCheck={false} rows={9} value={nomes}
                            onChange={e => setNomes(e.target.value)} aria-invalid={Boolean(erro)}
                            aria-describedby={erro ? "erro_nomes" : undefined}
                            placeholder={"Naruto\nGintama\nSolo Leveling"}/>
                    </label>
                    {erro && <p id="erro_nomes" className="erro" role="alert">{erro}</p>}
                    <div className={styles.botoes}>
                        <button type="submit" className="principal" disabled={carregando}>
                            <FunnelSimpleIcon size={20} aria-hidden="true"/>
                            {carregando ? "Filtrando…" : total > 0 ? `Filtrar ${contar(total, "obra", "obras")}` : "Filtrar"}
                        </button>
                        {(nomes || resposta) &&
                            <button type="button" className="secundario" onClick={limpar} disabled={carregando}>
                                <TrashIcon size={20} aria-hidden="true"/>
                                Limpar
                            </button>}
                    </div>
                </form>
                <section className={styles.resultados} aria-label="Resultados">{resultado()}</section>
            </div>
        </Tela>
    );
}

export default Filtro
