import { Link } from 'react-router-dom'

import { DiceFiveIcon } from '../../utils/icones'
import EstadoVazio from '../EstadoVazio/EstadoVazio'
import Tela from '../Tela/Tela'
import styles from './naoencontrada.module.css'

function NaoEncontrada(){
    return (
        <Tela titulo="Página não encontrada">
            <EstadoVazio tipo="duvida" titulo="Este endereço não existe">
                <p>Escolha uma tela no menu ou comece por um sorteio.</p>
                <Link to="/sortear" className={`principal ${styles.ir}`}>
                    <DiceFiveIcon size={20} aria-hidden="true"/>
                    Ir para o Sortear
                </Link>
            </EstadoVazio>
        </Tela>
    )
}

export default NaoEncontrada
