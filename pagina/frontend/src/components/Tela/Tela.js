import { useEffect } from 'react'

/** Moldura de todas as telas: título da aba, alvo do "Pular para o conteúdo" e cabeçalho. */
function Tela({ titulo, acao, children }){
    useEffect(() => { document.title = `${titulo} | Anti Shoujo` }, [titulo])

    return (
        <main id="conteudo" tabIndex={-1} className="pagina">
            <div className="cabecalho">
                <h1>{titulo}</h1>
                {acao}
            </div>
            {children}
        </main>
    )
}

export default Tela
