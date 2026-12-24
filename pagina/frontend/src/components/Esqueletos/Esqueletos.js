import cartao from '../CartaoObra/cartaoobra.module.css'
import styles from './esqueletos.module.css'

const Linhas = ({ larguras, className = styles.linha }) => larguras.map((width, i) => <span key={i} className={className} style={{width}}/>)

/**
 * Contornos no lugar dos cartões, na mesma moldura do CartaoObra, para a página não pular.
 * `motivo` reserva o espaço do porquê do sorteio. Quem anuncia a espera é o status da tela.
 */
function Esqueletos({ quantos, motivo = false }){
    return (
        <div className={`cartoes ${styles.pulso}`} aria-hidden="true">
            {Array.from({length: quantos}, (_, i) => (
                <div key={i} className={cartao.cartao}>
                    <div className={cartao.topo}>
                        <div className={cartao.identidade}>
                            <Linhas className={styles.titulo} larguras={["90%", "60%"]}/>
                            <Linhas larguras={["50%"]}/>
                            <div className={cartao.generos}><Linhas className={styles.genero} larguras={[52, 72]}/></div>
                        </div>
                        <div className={cartao.capa}><span className={styles.capa}/></div>
                        <div className={cartao.publico}>
                            <span className={styles.escala}/>
                            <Linhas larguras={["100%", "95%", "70%"]}/>
                        </div>
                    </div>
                    {motivo && <div><Linhas larguras={["95%", "45%", "85%", "35%"]}/></div>}
                    <div><Linhas larguras={["100%", "96%", "88%", "18%"]}/></div>
                    <div className={cartao.acoes}>
                        <span className={`${styles.botao} ${styles.adicionar}`}/>
                        <span className={`${styles.botao} ${styles.insight}`}/>
                    </div>
                </div>
            ))}
        </div>
    )
}

export default Esqueletos
