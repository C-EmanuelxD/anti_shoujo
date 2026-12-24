const API_URL = "http://127.0.0.1:5000"
const SEM_SERVIDOR = "O servidor não respondeu. Ligue-o com o comando do README e tente de novo."

export async function listarObras(nomes_mangas){
    const vazio = {obras: [], nao_encontradas: [], falhas: [], status: false}
    try{
        const url = `${API_URL}/obras?nomes=${encodeURIComponent(nomes_mangas)}`
        const response = await fetch(url, { method:"GET" })
        const data = await response.json()

        if(!response.ok){
            console.log("Erro na requisição de obras", response.status)
            return {...vazio, erro: data.erro}
        }
        return {...data, status: true}
    } catch (error) {
        console.log("Erro de requisição!", error)
        return {...vazio, erro: SEM_SERVIDOR}
    }
}

export async function classificarTexto(texto){
    try{
        const response = await fetch(`${API_URL}/classificar`, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({texto})
        })
        const data = await response.json()
        return response.ok ? {resultado: data} : {erro: data.erro}
    } catch (error) {
        console.log("Erro de requisição!", error)
        return {erro: SEM_SERVIDOR}
    }
}

async function pedir(caminho, opcoes){
    try{
        const response = await fetch(`${API_URL}${caminho}`, opcoes)
        const data = await response.json()
        return response.ok ? data : {erro: data.erro}
    } catch (error) {
        console.log("Erro de requisição!", error)
        return {erro: SEM_SERVIDOR}
    }
}

export function sortearObras(parametros){
    return pedir(`/sortear?${new URLSearchParams(parametros)}`)
}

export function atualizarBiblioteca(){
    return pedir("/biblioteca/atualizar", {method: "POST"})
}

export function buscarInsight(id){
    return pedir(`/insight/${id}`)
}

export function listarBiblioteca(){
    return pedir("/biblioteca")
}

export function adicionarNaBiblioteca(id){
    return pedir("/biblioteca", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id})
    })
}

function enviar(caminho, corpo){
    return pedir(caminho, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(corpo)
    })
}

/** Tira da página (ou devolve) uma obra que já tinha saído do Mihon. */
export function mudarForaDoMihon({ nome, id_anilist }, guardar){
    return enviar("/biblioteca/fora_do_mihon", {titulo: nome, id_anilist, guardar})
}

export function buscarSincronizacao(){
    return pedir("/sincronizacao")
}

export function ligarSincronizacao(ligada){
    return enviar("/sincronizacao", {ligada})
}

export function trocarSenhaSincronizacao(){
    return enviar("/sincronizacao/senha", {})
}

export function removerDaBiblioteca(id){
    return pedir(`/biblioteca/${id}`, {method: "DELETE"})
}
