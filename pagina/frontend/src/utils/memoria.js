import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

const CHAVE = "anti-shoujo:telas:2"
const Memoria = createContext(null)

function ler(){
    try{
        return JSON.parse(sessionStorage.getItem(CHAVE)) || {}
    } catch {
        return {}
    }
}

/**
 * Guarda o estado das telas acima das rotas. Ao trocar de rota o React desmonta a tela,
 * e um useState comum perderia o sorteio, os textos digitados e os filtros.
 * Chaves com "_" no início valem só até recarregar a página; as outras, até fechar a aba.
 */
export function ProvedorMemoria({ children }){
    const [valores, setValores] = useState(ler)

    useEffect(() => {
        const espera = setTimeout(() => {
            const duraveis = Object.entries(valores).filter(([chave]) => !chave.startsWith("_"))
            try{
                sessionStorage.setItem(CHAVE, JSON.stringify(Object.fromEntries(duraveis)))
            } catch (error) {
                console.log("Não foi possível guardar as telas.", error)
            }
        }, 200)
        return () => clearTimeout(espera)
    }, [valores])

    const contexto = useMemo(() => ({valores, setValores}), [valores])
    return <Memoria.Provider value={contexto}>{children}</Memoria.Provider>
}

/** Como useState, mas o valor continua lá quando a tela sai e volta. */
export function useMemoria(chave, valorInicial){
    const { valores, setValores } = useContext(Memoria)
    const [inicial] = useState(valorInicial)
    const definir = useCallback(novo => setValores(atuais => {
        const anterior = chave in atuais ? atuais[chave] : inicial
        return {...atuais, [chave]: typeof novo === "function" ? novo(anterior) : novo}
    }), [chave, inicial, setValores])
    return [chave in valores ? valores[chave] : inicial, definir]
}

/** Quais obras estão na biblioteca, igual em todas as telas. */
export function useGuardadas(){
    const [guardadas, setGuardadas] = useMemoria("biblioteca.guardadas", {})
    const marcar = useCallback((id, valor) => setGuardadas(g => ({...g, [id]: valor})), [setGuardadas])
    /** O servidor acabou de responder: vale o que ele diz. */
    const conferir = useCallback(obras => setGuardadas(g => ({
        ...g, ...Object.fromEntries(obras.map(o => [o.id, Boolean(o.biblioteca)]))
    })), [setGuardadas])
    return { guardadas, marcar, conferir }
}
