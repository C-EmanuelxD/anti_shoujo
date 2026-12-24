import { useState } from 'react'
import { toast } from 'react-toastify'

import { adicionarNaBiblioteca } from '../../API/obrasApi'
import { CheckIcon, PlusIcon } from '../../utils/icones'
import { useGuardadas } from '../../utils/memoria'
import styles from './botaobiblioteca.module.css'

function BotaoBiblioteca({ id, nome, situacao, descritoPor }){
    const { guardadas, marcar } = useGuardadas()
    const [ocupado, setOcupado] = useState(false)
    const guardada = guardadas[id] ?? Boolean(situacao)

    async function adicionar(){
        if(guardada || ocupado) return
        setOcupado(true)
        const { erro } = await adicionarNaBiblioteca(id)
        setOcupado(false)
        if(erro){
            toast.error(erro)
            return
        }
        marcar(id, true)
        toast.success(`${nome} adicionada à biblioteca, em “Ler”.`)
    }

    // aria-disabled em vez de disabled: quem usa o teclado não perde o foco ao adicionar.
    return (
        <button type="button" className="secundario" onClick={adicionar} aria-disabled={guardada || ocupado}
            aria-describedby={descritoPor}>
            {/* Os dois no mesmo lugar: um some enquanto o outro aparece. */}
            <span className={styles.icones} aria-hidden="true">
                <PlusIcon size={18} data-atual={!guardada}/>
                <CheckIcon size={18} data-atual={guardada}/>
            </span>
            {guardada ? "Na biblioteca" : ocupado ? "Adicionando…" : "Adicionar à biblioteca"}
        </button>
    )
}

export default BotaoBiblioteca
