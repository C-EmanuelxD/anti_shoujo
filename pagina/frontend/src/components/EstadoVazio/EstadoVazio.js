import Carregando from '../../img/LoadingIcon.png'
import Duvida from '../../img/NotImage.png'
import Inicio from '../../img/Inicio.png'
import styles from './estadovazio.module.css'

const IMAGENS = {
    inicio: {src: Inicio, width: 315, height: 360},
    carregando: {src: Carregando, width: 229, height: 220, className: styles.balanca},
    duvida: {src: Duvida, width: 359, height: 410}
}

function EstadoVazio({ tipo, titulo, children }){
    return (
        <div className={styles.estado} role="status">
            <img {...IMAGENS[tipo]} alt=""/>
            <h2>{titulo}</h2>
            {children && <div className={styles.texto}>{children}</div>}
        </div>
    )
}

export default EstadoVazio
