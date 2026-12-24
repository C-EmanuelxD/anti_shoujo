const NOMES = {
    Action: "ação", Adventure: "aventura", Comedy: "comédia", Drama: "drama", Ecchi: "ecchi", Fantasy: "fantasia",
    Horror: "terror", "Mahou Shoujo": "garotas mágicas", Mecha: "mecha", Music: "música", Mystery: "mistério",
    Psychological: "psicológico", Romance: "romance", "Sci-Fi": "ficção científica", "Slice of Life": "cotidiano",
    Sports: "esportes", Supernatural: "sobrenatural", Thriller: "suspense",
    Heterosexual: "casal hétero", "Male Protagonist": "protagonista masculino", "Female Protagonist": "protagonista feminina",
    School: "escola", "Primarily Teen Cast": "elenco adolescente", "Primarily Adult Cast": "elenco adulto",
    "Primarily Male Cast": "elenco masculino", "Primarily Female Cast": "elenco feminino", Dungeon: "masmorras",
    Medicine: "medicina", Maids: "maids", Football: "futebol", Adoption: "adoção", Detective: "detetives",
    Magic: "magia", Swordplay: "espadas", Demons: "demônios", Reincarnation: "reencarnação", Revenge: "vingança",
    "Martial Arts": "artes marciais", "Coming of Age": "amadurecimento", "Time Manipulation": "viagem no tempo",
    "Video Games": "videogames", "Super Power": "superpoderes", "Love Triangle": "triângulo amoroso",
    "Female Harem": "harém feminino", "Male Harem": "harém masculino", "Age Gap": "diferença de idade",
    "Boys' Love": "BL", Yuri: "yuri", Bisexual: "bissexual", "LGBTQ+ Themes": "temas LGBTQ+",
    "Mixed Gender Harem": "harém misto", Polyamorous: "poliamor", "Full Color": "colorido", Work: "trabalho",
    Family: "família", "Family Life": "vida em família", Tsundere: "tsundere", Dragons: "dragões", Monster: "monstros",
    Tragedy: "tragédia", "Royal Affairs": "intrigas da realeza", "Body Horror": "horror corporal", Nudity: "nudez",
    Gods: "deuses", "School Club": "clube escolar", Episodic: "episódico", Drugs: "drogas", Suicide: "suicídio",
    "Death Game": "jogo mortal", Curses: "maldições", Amnesia: "amnésia", Fashion: "moda", Acting: "atuação",
    Ghost: "fantasmas", Asexual: "assexual", Witch: "bruxas", "Anti-Hero": "anti-herói", Torture: "tortura",
    Parenthood: "paternidade ou maternidade", Cannibalism: "canibalismo", Terrorism: "terrorismo",
    "Monster Girl": "garotas monstro", Twins: "gêmeos", War: "guerra", Slavery: "escravidão", Medieval: "medieval",
    "Reverse Isekai": "isekai reverso", "Boarding School": "internato", Economics: "economia"
}

const lista = new Intl.ListFormat("pt-BR", {type: "conjunction"})

export const traduzir = nome => NOMES[nome] || nome.toLowerCase()
export const maiuscula = texto => texto.charAt(0).toUpperCase() + texto.slice(1)
export const enumerar = itens => lista.format(itens)
export const numero = n => n.toLocaleString("pt-BR")
export const contar = (n, um, varios) => `${numero(n)} ${n === 1 ? um : varios}`

/** O tipo da obra pelo país de origem; vazio quando não se sabe. */
const TIPOS = {JP: "Mangá", KR: "Manhwa", CN: "Manhua", TW: "Manhua"}
export const tipoDaObra = pais => TIPOS[pais] || ""

/** Ignora acentos e maiúsculas, para a busca. */
export const simplificar = texto => texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()

/** A AniList manda a sinopse em HTML; aqui vira texto comum. */
export function limparSinopse(html){
    const comQuebras = (html || "").replace(/<br\s*\/?>/gi, "\n")
    const texto = new DOMParser().parseFromString(comQuebras, "text/html").body.textContent
    return texto.replace(/[ \t]+/g, " ").replace(/\s*\n\s*\n\s*/g, "\n\n").trim()
}
