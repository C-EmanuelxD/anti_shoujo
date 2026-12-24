import { GenderFemaleIcon, GenderMaleIcon, QuestionIcon } from '../../utils/icones'
import { enumerar } from '../../utils/textos'
import styles from './regua.module.css'

const VEREDITOS = {
    masculino: "Voltada a homens",
    incerto: "Público incerto",
    feminino: "Voltada a mulheres"
}

const PALPITES = {
    masculino: "Talvez voltada a homens",
    incerto: "Público incerto",
    feminino: "Talvez voltada a mulheres"
}

const CURTOS = {masculino: "Para homens", incerto: "Incerto", feminino: "Para mulheres"}
const CURTOS_PALPITE = {masculino: "Talvez para homens", incerto: "Incerto", feminino: "Talvez para mulheres"}

const ICONES = {masculino: GenderMaleIcon, incerto: QuestionIcon, feminino: GenderFemaleIcon}

const ehOficial = analise => analise.origem_veredito === "demografia oficial"
/** Com aviso (não é romance, texto curto...) a estimativa vale menos, e o nome do veredito diz isso. */
const ehPalpite = analise => Boolean(analise.aviso) && !ehOficial(analise)

/** O veredito em poucas palavras, para a etiqueta da capa. */
export const rotuloVeredito = analise => (ehPalpite(analise) ? CURTOS_PALPITE : CURTOS)[analise.veredito]

/** Quem usa decide a posição, por `className`. */
export function EtiquetaVeredito({ analise, className = "" }){
    const Icone = ICONES[analise.veredito]
    return (
        <span className={`${styles.etiqueta} ${styles[`fundo_${analise.veredito}`]} ${className}`}>
            <Icone size={16} weight="bold" aria-hidden="true"/>
            {rotuloVeredito(analise)}
        </span>
    )
}

const porcento = valor => Math.round(valor * 100)

/** A chance do lado do veredito: "99% de chance de ser para homens". Nunca 0% nem 100%. */
function chance(p, veredito){
    const mulheres = veredito === "incerto" ? p > 0.5 : veredito === "feminino"
    const valor = Math.min(Math.max(porcento(mulheres ? p : 1 - p), 1), 99)
    return `${valor}% de chance de ser para ${mulheres ? "mulheres" : "homens"}`
}

function protagonista(analise){
    if(analise.protagonista_tag){
        return `Protagonista ${analise.protagonista_tag}.`
    }
    const p = analise.prob_protagonista_feminina
    if(p === null) return ""
    if(p >= 0.65) return `Protagonista provavelmente feminina (${porcento(p)}%).`
    if(p <= 0.35) return `Protagonista provavelmente masculina (${porcento(1 - p)}%).`
    return "Não dá para saber se protagonista é homem ou mulher."
}

/**
 * O veredito em palavras e a posição da obra entre os dois públicos.
 * Com `titulo={false}` o veredito não se repete ao lado de uma EtiquetaVeredito.
 */
function Regua({ analise, titulo = true }){
    const { veredito, demografia = [], limites, aviso } = analise
    const oficial = ehOficial(analise)
    // Quem lê a obra diz mais sobre o público do que a sinopse.
    const pelosLeitores = typeof analise.prob_leitores === "number"
    const p = pelosLeitores ? analise.prob_leitores : analise.prob_publico_feminino
    const fonte = pelosLeitores ? "Por quem lê" : "Pela sinopse"
    const motivo = !oficial && !pelosLeitores && analise.motivo_gemini
    const nomes = ehPalpite(analise) ? PALPITES : VEREDITOS
    const Icone = ICONES[veredito]
    const lugar = Math.min(Math.max(p * 100, 1.5), 98.5)

    return (
        <div className={styles.regua}>
            {titulo && (
                <p className={`${styles.veredito} ${styles[veredito]}`}>
                    <Icone size={28} aria-hidden="true"/>
                    <span>{nomes[veredito]}</span>
                </p>
            )}
            {p !== null && (
                // Só para os olhos: a frase logo abaixo diz o mesmo ao leitor de tela.
                <div aria-hidden="true">
                    <div className={styles.escala}>
                        <span className={styles.lado_homens} style={{width: `${limites[0] * 100}%`}}/>
                        <span className={styles.meio} style={{width: `${(limites[1] - limites[0]) * 100}%`}}/>
                        <span className={styles.lado_mulheres}/>
                        <span className={styles.marcador} style={{left: `${lugar}%`, "--ate-o-meio": `${50 - lugar}cqw`}}/>
                    </div>
                    <div className={styles.pontas}><span>Homens</span><span>Mulheres</span></div>
                </div>
            )}
            <p className={styles.detalhe}>
                {oficial && `Demografia oficial: ${enumerar(demografia)}. `}
                {p !== null && `${fonte}, ${chance(p, veredito)}. `}
                {protagonista(analise)}
            </p>
            {motivo && <p className={styles.detalhe}>Leitura do Gemini: {motivo}</p>}
            {aviso && <p className={styles.aviso}>{aviso}</p>}
        </div>
    )
}

export default Regua
