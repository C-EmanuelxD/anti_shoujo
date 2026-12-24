import { useState } from 'react'

import { ArrowSquareOutIcon, TrashIcon } from '../../utils/icones'
import Capa from '../Capa/Capa'
import Insight from '../Insight/Insight'
import Janela from '../Janela/Janela'
import Sinopse from '../Sinopse/Sinopse'
import styles from './biblioteca.module.css'

function Detalhes({ obra, aoFechar, aoRemover }){
    const [removendo, setRemovendo] = useState(false)
    const [erro, setErro] = useState("")

    async function remover(){
        if(removendo) return
        setRemovendo(true)
        setErro(await aoRemover(obra) || "")
        setRemovendo(false)
    }

    return (
        <Janela titulo={obra.nome} capa={obra.imagem_capa} aoFechar={aoFechar}>
            <div className={styles.dentro}>
                <div className={styles.capa_detalhes}><Capa url={obra.imagem_capa} nome={obra.nome}/></div>
                <div className={styles.dados}>
                    <dl>
                        {obra.letra && <div><dt>Sua nota</dt><dd>{obra.letra}</dd></div>}
                        <div><dt>Capítulos lidos</dt><dd>{obra.capitulos_lidos}{obra.capitulos && ` de ${obra.capitulos}`}</dd></div>
                        {obra.nota && <div><dt>Nota na AniList</dt><dd>{obra.nota}</dd></div>}
                    </dl>
                    {obra.origem === "fora_do_mihon" && <p className={styles.fora}>Esta obra saiu do Mihon. Ela e a sua nota continuam aqui até você removê-la.</p>}
                    <Sinopse html={obra.sinopse}/>
                    <div className={styles.acoes}>
                        {obra.id > 0 && <Insight id={obra.id} nome={obra.nome} embutido/>}
                        {obra.link_obra && <a href={obra.link_obra} target="_blank" rel="noreferrer" className="link-botao">Ver na AniList<ArrowSquareOutIcon size={18} aria-hidden="true"/></a>}
                        {obra.origem !== "mihon" &&
                            <button type="button" className="link-botao" aria-disabled={removendo} onClick={remover}>
                                <TrashIcon size={18} aria-hidden="true"/>{removendo ? "Removendo…" : "Remover da biblioteca"}
                            </button>}
                    </div>
                    {erro && <p className="erro" role="alert">{erro}</p>}
                </div>
            </div>
        </Janela>
    )
}

export default Detalhes
