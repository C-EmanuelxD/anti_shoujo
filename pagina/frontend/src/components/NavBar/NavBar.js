import { NavLink } from "react-router-dom";

import { ArticleIcon, BookOpenIcon, BooksIcon, DiceFiveIcon, FunnelSimpleIcon } from '../../utils/icones'
import { useMemoria } from '../../utils/memoria'
import styles from './NavBar.module.css'

// O complemento some da vista em telas estreitas, mas o leitor de tela sempre diz o nome inteiro.
const TELAS = [
    {rota: "/", nome: "Filtrar", complemento: "obras", Icone: FunnelSimpleIcon},
    {rota: "/texto", nome: "Analisar", complemento: "sinopse", Icone: ArticleIcon},
    {rota: "/sortear", nome: "Sortear", Icone: DiceFiveIcon},
    {rota: "/biblioteca", nome: "Biblioteca", Icone: BooksIcon}
]

function NavBar(){
    // A Biblioteca guarda aba e filtros no endereço; o menu volta para onde a pessoa estava.
    const [consulta] = useMemoria("biblioteca.consulta", "")
    const destino = rota => rota === "/biblioteca" && consulta ? `${rota}?${consulta}` : rota

    return (
        <header className={styles.barra}>
            <a className="pular" href="#conteudo">Pular para o conteúdo</a>
            <div className={styles.dentro}>
                <span className={styles.marca}>
                    <BookOpenIcon size={26} aria-hidden="true"/>
                    Anti Shoujo
                </span>
                <nav className={styles.telas} aria-label="Telas">
                    {TELAS.map(({ rota, nome, complemento, Icone }) => (
                        <NavLink key={rota} to={destino(rota)} end
                            className={({ isActive }) => `${styles.tela} ${isActive ? styles.atual : ""}`}>
                            {({ isActive }) => (
                                <>
                                    <Icone size={22} weight={isActive ? "fill" : "regular"} aria-hidden="true"/>
                                    <span>{nome}{complemento && <span className={styles.complemento}> {complemento}</span>}</span>
                                </>
                            )}
                        </NavLink>
                    ))}
                </nav>
            </div>
        </header>
    );
}

export default NavBar
