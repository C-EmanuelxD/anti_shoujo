import { toast } from 'react-toastify'

import { ArrowCounterClockwiseIcon } from './icones'

/** Aviso com volta: a ação já foi feita, e a pessoa tem 10 segundos para desfazer. */
export function avisarComDesfazer(mensagem, desfazer){
    toast.info(({ closeToast }) => (
        <div className="aviso-desfazer">
            <span>{mensagem}</span>
            <button type="button" className="secundario" onClick={() => { closeToast(); desfazer() }}>
                <ArrowCounterClockwiseIcon size={18} aria-hidden="true"/>Desfazer
            </button>
        </div>
    ), {autoClose: 10000, closeOnClick: false})
}
