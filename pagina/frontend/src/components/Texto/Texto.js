import { useRef } from 'react'

import { classificarTexto } from '../../API/obrasApi'
import { MagnifyingGlassIcon, SparkleIcon } from '../../utils/icones'
import { useMemoria } from '../../utils/memoria'
import EstadoVazio from '../EstadoVazio/EstadoVazio'
import Regua from '../Regua/Regua'
import Tela from '../Tela/Tela'
import styles from './texto.module.css'

function Texto(){
    const [texto, setTexto] = useMemoria("texto.texto", "")
    const [resultado, setResultado] = useMemoria("texto.resultado", null)
    const [carregando, setCarregando] = useMemoria("_texto.carregando", false)
    const [erro, setErro] = useMemoria("_texto.erro", "")
    const [analisado, setAnalisado] = useMemoria("texto.analisado", "")
    const campo = useRef(null)
    const mudou = Boolean(resultado) && texto.trim() !== analisado

    async function analisar(e){
        e.preventDefault()
        setErro("")
        if(texto.trim() === ""){
            setErro("Cole uma sinopse primeiro.")
            campo.current.focus()
            return
        }
        setCarregando(true)
        const r = await classificarTexto(texto)
        setCarregando(false)
        // Se falhar, a análise anterior continua na tela.
        if(r.resultado){
            setResultado(r.resultado)
            setAnalisado(texto.trim())
        }else{
            setErro(r.erro || "A análise não funcionou. Tente de novo em um minuto.")
        }
    }

    function saida(){
        if(carregando) return <EstadoVazio tipo="carregando" titulo="Lendo a sinopse…"/>
        if(resultado){
            return (
                <div className={styles.resultado} role="status">
                    {mudou && <p className="desatualizado">O texto mudou. Analise de novo para atualizar.</p>}
                    <div className={`${styles.leitura} ${mudou ? styles.antigo : ""}`}>
                        {/* A leitura do Gemini sai da régua para ganhar destaque logo abaixo. */}
                        <Regua analise={{...resultado, motivo_gemini: null}}/>
                        {resultado.motivo_gemini && (
                            <div className={styles.gemini}>
                                <SparkleIcon size={22} aria-hidden="true"/>
                                <div>
                                    <h2 className={styles.gemini_titulo}>Leitura do Gemini</h2>
                                    <p>{resultado.motivo_gemini}</p>
                                </div>
                            </div>
                        )}
                    </div>
                </div>
            )
        }
        return (
            <EstadoVazio tipo="inicio" titulo="O resultado aparece aqui">
                Use para obras que não estão na AniList. Funciona melhor com romances e sinopses completas.
            </EstadoVazio>
        )
    }

    return (
        <Tela titulo="Analisar sinopse">
            <div className={styles.colunas}>
                <form className={styles.entrada} onSubmit={analisar}>
                    <label className="rotulo">
                        Sinopse, em português ou inglês
                        <textarea ref={campo} className={`campo ${styles.sinopse}`} name="sinopse" autoComplete="off" rows={12} value={texto}
                            maxLength={20000} onChange={e => setTexto(e.target.value)} aria-invalid={Boolean(erro)}
                            aria-describedby={erro ? "erro_sinopse" : undefined}/>
                    </label>
                    {erro && <p id="erro_sinopse" className="erro" role="alert">{erro}</p>}
                    <div className={styles.envio}>
                        <p id="aviso_privacidade" className={styles.nota}>
                            Com uma chave do Gemini configurada, o texto também vai para o Google, que pode usá-lo
                            para melhorar seus produtos. Não cole nada pessoal.
                        </p>
                        <button type="submit" className="principal" disabled={carregando} aria-describedby="aviso_privacidade">
                            <MagnifyingGlassIcon size={20} aria-hidden="true"/>
                            {carregando ? "Analisando…" : "Analisar"}
                        </button>
                    </div>
                </form>
                <section className={styles.painel} aria-label="Resultado">{saida()}</section>
            </div>
        </Tela>
    )
}

export default Texto
