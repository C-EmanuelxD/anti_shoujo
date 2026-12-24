import { useEffect, useRef, useState } from 'react'

import { BookOpenIcon } from '../../utils/icones'
import styles from './capa.module.css'

/**
 * Tenta a capa maior, depois a original e, por fim, um espaço do mesmo tamanho.
 * `aoPronta` avisa que já há o que mostrar: a imagem carregou ou não existe.
 */
function Capa({ url, nome, className = "", aoPronta }){
    const [falhas, setFalhas] = useState(0)
    const opcoes = url ? [...new Set([url.replace("/cover/small/", "/cover/medium/"), url])] : []
    const endereco = opcoes[falhas]
    const imagem = useRef(null)

    // Imagem em cache pode terminar antes de o onLoad ser ouvido.
    useEffect(() => {
        if(!endereco || (imagem.current.complete && imagem.current.naturalWidth > 0)) aoPronta?.()
    }, [endereco, aoPronta])

    if(!endereco){
        return (
            <span className={`${styles.sem_capa} ${className}`} role="img" aria-label={`${nome}, sem capa`}>
                <BookOpenIcon size={32} aria-hidden="true"/>
                Sem capa
            </span>
        )
    }

    return (
        <img
            ref={imagem}
            className={`${styles.capa} ${className}`}
            src={endereco}
            alt={`Capa de ${nome}`}
            width={200}
            height={300}
            loading="lazy"
            onLoad={aoPronta}
            onError={() => setFalhas(falhas + 1)}
        />
    )
}

export default Capa
