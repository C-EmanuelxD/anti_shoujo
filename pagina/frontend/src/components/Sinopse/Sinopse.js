import { useEffect, useMemo, useRef, useState } from 'react'
import { limparSinopse } from '../../utils/textos'
import styles from './sinopse.module.css'

/** As mesmas de `.curta`. */
const LINHAS = 3

function Sinopse({ html, descritoPor }){
    const texto = useMemo(() => limparSinopse(html), [html])
    const [aberta, setAberta] = useState(false)
    const [cortada, setCortada] = useState(false)
    const ref = useRef(null)

    useEffect(() => {
        if(aberta) return undefined
        // Pela altura da linha, e não da caixa: ao fechar, a caixa ainda está encolhendo.
        function medir(){
            if(!ref.current) return
            setCortada(ref.current.scrollHeight > LINHAS * parseFloat(getComputedStyle(ref.current).lineHeight) + 1)
        }
        medir()
        // A fonte da página pode chegar depois e mudar o número de linhas.
        let ativo = true
        document.fonts?.ready.then(() => ativo && medir())
        window.addEventListener("resize", medir)
        return () => {
            ativo = false
            window.removeEventListener("resize", medir)
        }
    }, [aberta, texto])

    if(!texto) return <p className={styles.vazia}>Sem sinopse.</p>

    return (
        <div>
            <p ref={ref} className={`${styles.texto} ${aberta ? "" : styles.curta} ${cortada && !aberta ? styles.fechada : ""}`}>{texto}</p>
            {(cortada || aberta) &&
                <button type="button" className="link-botao" aria-expanded={aberta} aria-describedby={descritoPor} onClick={() => setAberta(!aberta)}>
                    {aberta ? "Ler menos" : "Ler mais"}
                </button>}
        </div>
    )
}

export default Sinopse
