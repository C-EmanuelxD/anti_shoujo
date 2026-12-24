import { useCallback, useEffect, useState } from 'react'

import { buscarSincronizacao } from '../../API/obrasApi'

const INTERVALO = 15000

/** Situação da sincronização com o celular, conferida enquanto a página está à vista. */
export function useSincronizacao(){
    const [situacao, setSituacao] = useState(null)

    const conferir = useCallback(async () => {
        const r = await buscarSincronizacao()
        // Sem resposta, vale a última: quem avisa do servidor desligado é a lista.
        if(!r.erro || "ligada" in r) setSituacao(r)
    }, [])

    useEffect(() => {
        const seVisivel = () => { if(document.visibilityState === "visible") conferir() }
        conferir()
        const relogio = setInterval(seVisivel, INTERVALO)
        document.addEventListener("visibilitychange", seVisivel)
        return () => {
            clearInterval(relogio)
            document.removeEventListener("visibilitychange", seVisivel)
        }
    }, [conferir])

    return [situacao, setSituacao]
}
