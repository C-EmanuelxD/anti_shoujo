import { useId, useLayoutEffect, useRef } from 'react'

import { XIcon } from '../../utils/icones'
import styles from './janela.module.css'

/** O mesmo --tempo-saida de index.css. */
const SAIDA = 150

/**
 * O <dialog> do navegador já cuida do foco e da tecla Esc.
 * `capa` é opcional: a url da imagem que aparece desfocada atrás do título.
 */
function Janela({ titulo, capa, aoFechar, children }){
    const ref = useRef(null)
    const id = useId()
    const saida = useRef(null)
    // Selecionar um texto e soltar o mouse fora da janela não é um clique no fundo.
    const noFundo = useRef(false)
    const fechar = () => ref.current.close()

    // Antes da pintura, para o conteúdo já poder ser medido quando seus efeitos rodarem.
    useLayoutEffect(() => {
        const janela = ref.current
        const origem = document.activeElement
        janela.showModal()
        // Devolve o foco ao que abriu a janela.
        return () => {
            clearTimeout(saida.current)
            if(!janela.open) return
            janela.close()
            origem?.focus()
        }
    }, [])

    /** Ao fechar, o navegador já devolve o foco; o conteúdo só fica na página até terminar de sumir. */
    function sair(){
        // O StrictMode fecha e reabre ao montar.
        if(ref.current.open) return
        clearTimeout(saida.current)
        saida.current = setTimeout(aoFechar, SAIDA)
    }

    return (
        <dialog ref={ref} className={styles.janela} aria-labelledby={id} onClose={sair}
            onPointerDown={e => { noFundo.current = e.target === ref.current }}
            onClick={e => noFundo.current && e.target === ref.current && fechar()}>
            <div className={`${styles.topo} ${capa ? styles.com_capa : ""}`}>
                {capa && (
                    <div className={styles.fundo} aria-hidden="true">
                        <div className={styles.desfocada} style={{backgroundImage: `url(${JSON.stringify(capa)})`}}/>
                    </div>
                )}
                <h2 id={id} className={styles.titulo}>{titulo}</h2>
                <button type="button" className={`botao-icone ${styles.fechar}`} aria-label="Fechar" onClick={fechar}>
                    <XIcon size={22} aria-hidden="true"/>
                </button>
            </div>
            <div className={styles.corpo}>{children}</div>
        </dialog>
    )
}

export default Janela
