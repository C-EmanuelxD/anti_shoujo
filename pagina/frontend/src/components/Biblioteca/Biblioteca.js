import { useCallback, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useNavigationType, useSearchParams } from 'react-router-dom'
import { toast } from 'react-toastify'

import { adicionarNaBiblioteca, atualizarBiblioteca, listarBiblioteca, mudarForaDoMihon, removerDaBiblioteca } from '../../API/obrasApi'
import { avisarComDesfazer } from '../../utils/avisos'
import { ArrowClockwiseIcon, DeviceMobileIcon, ListBulletsIcon, MagnifyingGlassIcon, SquaresFourIcon, UploadSimpleIcon } from '../../utils/icones'
import { useGuardadas, useMemoria } from '../../utils/memoria'
import { simplificar } from '../../utils/textos'
import Capa from '../Capa/Capa'
import EstadoVazio from '../EstadoVazio/EstadoVazio'
import Sincronizacao from '../Sincronizacao/Sincronizacao'
import { useSincronizacao } from '../Sincronizacao/useSincronizacao'
import Tela from '../Tela/Tela'
import Detalhes from './Detalhes'
import styles from './biblioteca.module.css'

const ABAS = [
    {estado: "ler", nome: "Ler"},
    {estado: "lendo", nome: "Lendo"},
    {estado: "lidos", nome: "Lidos"},
    {estado: "dropados", nome: "Dropados"}
]
const MODOS = [
    {modo: "grade", nome: "Ver em grade", Icone: SquaresFourIcon},
    {modo: "lista", nome: "Ver em lista", Icone: ListBulletsIcon}
]
const LETRAS = ["S", "A", "B", "C", "D"]
const posicao = obra => obra.letra ? LETRAS.indexOf(obra.letra) : LETRAS.length
const porTitulo = (a, b) => a.nome.localeCompare(b.nome, "pt-BR")
const ORDENS = {
    letra: (a, b) => posicao(a) - posicao(b) || porTitulo(a, b),
    titulo: porTitulo,
    nota: (a, b) => Number(b.nota) - Number(a.nota) || porTitulo(a, b),
    capitulos: (a, b) => b.capitulos_lidos - a.capitulos_lidos || porTitulo(a, b)
}

/** Só aceita do endereço um valor que existe. */
const valido = (valor, opcoes, padrao) => opcoes.includes(valor) ? valor : padrao

/** Só o S tem fundo cheio, para as favoritas saltarem aos olhos. */
function Letra({ letra, className = "" }){
    return (
        <b className={`${styles.letra} ${letra === "S" ? styles.letra_s : ""} ${className}`}>
            <span className={styles.so_leitor}>Sua nota: </span>{letra}
        </b>
    )
}

function Grade({ obras, aoAbrir }){
    return (
        <ul className={styles.grade}>
            {obras.map(obra => (
                <li key={obra.chave} className={styles.item}>
                    <button type="button" className={styles.obra} onClick={() => aoAbrir(obra)}>
                        <span className={styles.capa}>
                            <Capa url={obra.imagem_capa} nome={obra.nome}/>
                            {obra.letra && <Letra letra={obra.letra} className={styles.na_capa}/>}
                        </span>
                        <span className={styles.nome}>{obra.nome}</span>
                    </button>
                </li>
            ))}
        </ul>
    )
}

function Lista({ obras, aoAbrir }){
    return (
        <>
            {/* Só para os olhos: cada linha já diz ao leitor de tela o que é cada número. */}
            <div className={styles.colunas} aria-hidden="true">
                <span className={styles.coluna_titulo}>Título</span>
                <span className={styles.coluna_letra}>Sua nota</span>
                <span>Capítulos lidos</span>
                <span className={styles.coluna_nota}>AniList</span>
            </div>
            <ul className={styles.lista}>
                {obras.map(obra => (
                    <li key={obra.chave} className={styles.item_lista}>
                        <button type="button" className={styles.linha} onClick={() => aoAbrir(obra)}>
                            <span className={styles.miniatura} aria-hidden="true">
                                {/* Sem capa, o aviso em texto não cabe na miniatura. */}
                                {obra.imagem_capa && <Capa url={obra.imagem_capa} nome={obra.nome} className={styles.capa_mini}/>}
                            </span>
                            <span className={styles.nome_linha}>{obra.nome}</span>{" "}
                            <span className={styles.celula_letra}>{obra.letra && <Letra letra={obra.letra}/>}</span>{" "}
                            <span className={styles.capitulos}>
                                <span className={styles.rotulo_capitulos}>Capítulos lidos: </span>
                                <span className={styles.lidos}>{obra.capitulos_lidos}</span>{" "}
                                {obra.capitulos && <span className={styles.total}>de {obra.capitulos}</span>}
                            </span>{" "}
                            <span className={styles.celula_nota}>
                                {obra.nota && <><span className={styles.so_leitor}>Nota na AniList: </span>{obra.nota}</>}
                            </span>
                        </button>
                    </li>
                ))}
            </ul>
        </>
    )
}

function Biblioteca(){
    // Aba e filtros ficam no endereço: dá para salvar o link e usar o Voltar do navegador.
    const [params, setParams] = useSearchParams()
    const [, setConsulta] = useMemoria("biblioteca.consulta", "")
    const aba = valido(params.get("aba"), ABAS.map(a => a.estado), "ler")
    const letra = valido(params.get("nota"), LETRAS, "")
    const ordem = valido(params.get("ordem"), Object.keys(ORDENS), "letra")
    // A busca tem cópia local, para o campo não esperar o endereço a cada tecla.
    const [busca, setBusca] = useState(params.get("busca") || "")
    const chegada = useNavigationType()

    // A lista guardada aparece na hora, enquanto a nova é buscada.
    const [obras, setObras] = useMemoria("_biblioteca.obras", null)
    const [erro, setErro] = useState("")
    const [atualizando, setAtualizando] = useMemoria("_biblioteca.atualizando", false)
    const { marcar } = useGuardadas()
    const [modo, setModo] = useMemoria("biblioteca.modo", "grade")
    const [aberta, setAberta] = useState(null)
    const [situacao, setSituacao] = useSincronizacao()
    const [sincronizando, setSincronizando] = useState(false)
    const vista = useRef(null)

    /** Devolve se deu certo. */
    const carregar = useCallback(async () => {
        const r = await listarBiblioteca()
        setErro(r.erro || "")
        if(!r.erro) setObras(r.obras)
        return !r.erro
    }, [setObras])

    useEffect(() => { carregar() }, [carregar])

    // Chegou algo do celular: a lista se atualiza sozinha.
    const versao = situacao?.biblioteca
    useEffect(() => {
        if(!versao) return
        if(vista.current && vista.current !== versao) carregar()
        vista.current = versao
    }, [versao, carregar])

    useEffect(() => {
        setConsulta(params.toString())
        if(chegada === "POP") setBusca(params.get("busca") || "")
    }, [params, chegada, setConsulta])

    /** Trocar de aba entra no histórico do navegador; ajustar filtros, não. */
    function mudar(nome, valor, padrao = ""){
        setParams(atuais => {
            const novos = new URLSearchParams(atuais)
            if(valor === padrao) novos.delete(nome)
            else novos.set(nome, valor)
            return novos
        }, {replace: nome !== "aba"})
    }

    async function atualizar(){
        setAtualizando(true)
        const r = await atualizarBiblioteca()
        if(r.erro){
            toast.error(r.erro)
        }else if(r.atualizada){
            // Se a lista não vier, a tela mostra o erro com "Tentar de novo".
            if(await carregar()) toast.success("Biblioteca atualizada.")
        }else{
            toast.info("Nenhum backup novo na pasta mihon_data.")
        }
        if(r.aviso) toast.warning(r.aviso)
        setAtualizando(false)
    }

    /** Devolve o erro, se houver: um aviso comum ficaria atrás da janela aberta. */
    async function remover(obra){
        const fora = obra.origem === "fora_do_mihon"
        const { erro } = await (fora ? mudarForaDoMihon(obra, false) : removerDaBiblioteca(obra.id))
        if(erro) return erro
        // A janela precisa sair antes, porque a página atrás dela não recebe foco.
        flushSync(() => {
            setAberta(null)
            marcar(obra.id, false)
            // Pelo nome: a lista pode ter sido recarregada, com outras chaves.
            setObras(atuais => atuais.filter(o => o.id !== obra.id || o.nome !== obra.nome))
        })
        document.getElementById("conteudo")?.focus({preventScroll: true})
        avisarComDesfazer(`${obra.nome} removida da biblioteca.`, async () => {
            const { erro } = await (fora ? mudarForaDoMihon(obra, true) : adicionarNaBiblioteca(obra.id))
            if(erro){
                toast.error(erro)
                return
            }
            marcar(obra.id, true)
            carregar()
        })
    }

    if(erro && !obras){
        return (
            <Tela titulo="Biblioteca">
                <EstadoVazio tipo="duvida" titulo="A biblioteca não abriu">
                    <p>{erro}</p>
                    <button type="button" className="secundario" onClick={carregar}><ArrowClockwiseIcon size={18} aria-hidden="true"/>Tentar de novo</button>
                </EstadoVazio>
            </Tela>
        )
    }
    if(!obras){
        return <Tela titulo="Biblioteca"><EstadoVazio tipo="carregando" titulo="Abrindo a biblioteca…"/></Tela>
    }

    // A contagem das abas acompanha a busca: dá para ver em qual aba a obra está.
    const termo = simplificar(busca.trim())
    const achadas = obras.filter(o => simplificar(o.nome).includes(termo) && (!letra || o.letra === letra))
    const daAba = achadas.filter(o => o.estado === aba).sort(ORDENS[ordem])
    const outras = ABAS.filter(a => a.estado !== aba && achadas.some(o => o.estado === a.estado))
    const filtrando = Boolean(termo || letra)

    const botoes = (
        <div className={styles.botoes}>
            {situacao && (
                <button type="button" className={`secundario ${styles.sincronizar}`} onClick={() => setSincronizando(true)}>
                    <DeviceMobileIcon size={20} weight={situacao.ligada ? "fill" : "regular"} aria-hidden="true"/>
                    <span className={styles.complemento}>Sincronizar com o Mihon</span>
                </button>
            )}
            <button type="button" className={`secundario ${styles.atualizar}`} onClick={atualizar} disabled={atualizando}>
                <UploadSimpleIcon size={20} aria-hidden="true"/>
                {/* No celular só a primeira palavra aparece; o leitor de tela diz tudo. */}
                <span>
                    {atualizando ? "Atualizando" : "Atualizar"}
                    <span className={styles.complemento}>{atualizando ? ", pode levar minutos" : " com backup do Mihon"}</span>
                    {atualizando && "…"}
                </span>
            </button>
        </div>
    )

    return (
        <Tela titulo="Biblioteca" acao={botoes}>
            {erro && (
                <p className={`desatualizado ${styles.falha}`} role="alert">
                    Esta lista pode estar desatualizada. {erro}
                    <button type="button" className="link-botao" onClick={carregar}><ArrowClockwiseIcon size={18} aria-hidden="true"/>Tentar de novo</button>
                </p>
            )}

            <div className={styles.abas} role="group" aria-label="Situação">
                {ABAS.map(({ estado, nome }) => (
                    <button key={estado} type="button" className={`${styles.aba} ${estado === aba ? styles.aba_atual : ""}`}
                        aria-pressed={estado === aba} onClick={() => mudar("aba", estado, "ler")}>
                        {nome} <span className={styles.contagem}>{achadas.filter(o => o.estado === estado).length}</span>
                    </button>
                ))}
            </div>
            <div className={styles.controles}>
                <div className={styles.busca}>
                    <MagnifyingGlassIcon size={20} className={styles.lupa} aria-hidden="true"/>
                    <input type="search" className={`campo ${styles.entrada}`} name="busca" autoComplete="off" spellCheck={false}
                        aria-label="Buscar por título" placeholder="Buscar por título…"
                        value={busca} onChange={e => { setBusca(e.target.value); mudar("busca", e.target.value) }}/>
                </div>
                <select className={`campo ${styles.seletor}`} name="nota" autoComplete="off" aria-label="Sua nota" value={letra}
                    onChange={e => mudar("nota", e.target.value)}>
                    <option value="">Todas as notas</option>
                    {LETRAS.map(l => <option key={l} value={l}>Nota {l}</option>)}
                </select>
                <select className={`campo ${styles.seletor}`} name="ordem" autoComplete="off" aria-label="Ordenar" value={ordem}
                    onChange={e => mudar("ordem", e.target.value, "letra")}>
                    <option value="letra">Por sua nota</option>
                    <option value="titulo">Por título</option>
                    <option value="nota">Por nota na AniList</option>
                    <option value="capitulos">Por capítulos lidos</option>
                </select>
                <div className={styles.modos} role="group" aria-label="Exibição">
                    {MODOS.map(({ modo: opcao, nome, Icone }) => (
                        <button key={opcao} type="button" className={`botao-icone ${opcao === modo ? styles.modo_atual : ""}`}
                            aria-label={nome} aria-pressed={opcao === modo} onClick={() => setModo(opcao)}>
                            <Icone size={22} weight={opcao === modo ? "fill" : "regular"} aria-hidden="true"/>
                        </button>
                    ))}
                </div>
            </div>

            {daAba.length > 0 && (modo === "lista"
                ? <Lista obras={daAba} aoAbrir={setAberta}/>
                : <Grade obras={daAba} aoAbrir={setAberta}/>)}
            {daAba.length === 0 && (
                <EstadoVazio tipo="duvida" titulo={filtrando ? "Nada com esses filtros nesta aba" : "Nenhuma obra nesta aba"}>
                    {filtrando && outras.length > 0 && `Há resultados em ${outras.map(a => a.nome).join(", ")}.`}
                    {filtrando && outras.length === 0 && "Confira a escrita ou escolha outra nota."}
                    {!filtrando && "Adicione obras pelas telas Filtrar obras e Sortear."}
                </EstadoVazio>
            )}
            {sincronizando && <Sincronizacao situacao={situacao} aoMudar={setSituacao} aoFechar={() => setSincronizando(false)}/>}
            {aberta && <Detalhes obra={aberta} aoFechar={() => setAberta(null)} aoRemover={remover}/>}
        </Tela>
    );
}

export default Biblioteca
