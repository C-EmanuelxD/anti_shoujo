import { useCallback, useEffect, useId, useState } from 'react'

import { BookOpenIcon, StarIcon } from '../../utils/icones'
import { contar, maiuscula, tipoDaObra, traduzir } from '../../utils/textos'
import BotaoBiblioteca from '../BotaoBiblioteca/BotaoBiblioteca'
import Capa from '../Capa/Capa'
import Insight from '../Insight/Insight'
import Regua, { EtiquetaVeredito } from '../Regua/Regua'
import Sinopse from '../Sinopse/Sinopse'
import styles from './cartaoobra.module.css'

const MAXIMO_GENEROS = 3
/** Com a imagem lenta, a carta vira assim mesmo. */
const ESPERA_CAPA = 1000

/**
 * Primeiro o que decide (nome e público), depois o porquê, a sinopse e as ações.
 * `ordem` é o lugar do cartão na fila e vira `--ordem` no CSS.
 * Com `novo`, a capa começa no verso e vira quando a imagem estiver pronta (`data-virar`).
 * `liberada` e `aoVirar(ordem)` deixam a tela virar as cartas em sequência.
 */
function CartaoObra({ obra, ordem, novo = false, liberada = true, aoVirar, children }){
    // Os botões se repetem em cada cartão; o título diz ao leitor de tela de qual obra são.
    const titulo = useId()
    const [pronta, setPronta] = useState(false)
    const revelar = useCallback(() => setPronta(true), [])

    useEffect(() => {
        if(!novo) return undefined
        const limite = setTimeout(revelar, ESPERA_CAPA)
        return () => clearTimeout(limite)
    }, [novo, revelar])

    const virada = novo && pronta && liberada
    useEffect(() => {
        if(virada) aoVirar?.(ordem)
    }, [virada, aoVirar, ordem])

    const tipo = tipoDaObra(obra.pais)
    const generos = (obra.generos || []).slice(0, MAXIMO_GENEROS)
    const capitulos = Number(obra.capitulos)

    return (
        <article className={styles.cartao} data-virar={novo ? (virada ? "frente" : "verso") : undefined}
            style={ordem === undefined ? undefined : {"--ordem": ordem}}>
            {/* O nome vem antes da capa no código: o leitor de tela ouve a obra e depois o veredito. */}
            <div className={styles.topo}>
                <div className={styles.identidade}>
                    <h2 id={titulo}>{obra.nome}</h2>
                    <p className={styles.numeros}>
                        {obra.link_obra && (
                            <a href={obra.link_obra} target="_blank" rel="noreferrer" aria-describedby={titulo}
                                aria-label={obra.nota ? `Nota ${obra.nota} na AniList` : undefined}>
                                {obra.nota ? <><StarIcon size={16} weight="bold" aria-hidden="true"/>{obra.nota}</> : "Ver na AniList"}
                            </a>
                        )}
                        {tipo && <span>{tipo}</span>}
                        {capitulos > 0 && <span>{contar(capitulos, "capítulo", "capítulos")}</span>}
                    </p>
                    {generos.length > 0 && (
                        <ul className={styles.generos} aria-label="Gêneros">
                            {generos.map(g => <li key={g} className="etiqueta">{maiuscula(traduzir(g))}</li>)}
                        </ul>
                    )}
                </div>
                <div className={styles.capa}>
                    <div className={styles.carta}>
                        <div className={styles.frente}><Capa url={obra.imagem_capa} nome={obra.nome} aoPronta={novo ? revelar : undefined}/></div>
                        {novo && <span className={styles.verso} aria-hidden="true"><BookOpenIcon size={40}/></span>}
                    </div>
                    <EtiquetaVeredito analise={obra} className={styles.veredito}/>
                </div>
                <div className={styles.publico}><Regua analise={obra} titulo={false}/></div>
            </div>
            {children}
            <Sinopse html={obra.sinopse} descritoPor={titulo}/>
            {obra.id > 0 &&
                <div className={styles.acoes}>
                    <BotaoBiblioteca id={obra.id} nome={obra.nome} situacao={obra.biblioteca} descritoPor={titulo}/>
                    <Insight id={obra.id} nome={obra.nome} capa={obra.imagem_capa} descritoPor={titulo}/>
                </div>}
        </article>
    )
}

export default CartaoObra
