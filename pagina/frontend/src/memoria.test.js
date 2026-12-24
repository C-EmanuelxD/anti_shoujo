import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { StrictMode } from 'react'
import { toast } from 'react-toastify'

import {
    adicionarNaBiblioteca, atualizarBiblioteca, buscarInsight, buscarSincronizacao, classificarTexto, ligarSincronizacao, listarBiblioteca, listarObras,
    mudarForaDoMihon, sortearObras
} from './API/obrasApi'
import Biblioteca from './components/Biblioteca/Biblioteca'
import Filtro from './components/Filtro/Filtro'
import Regua from './components/Regua/Regua'
import Sortear from './components/Sortear/Sortear'
import Texto from './components/Texto/Texto'
import { ProvedorMemoria } from './utils/memoria'

jest.mock('./API/obrasApi')
jest.mock('react-router-dom', () => {
    // Sempre o mesmo objeto, como no roteador de verdade enquanto o endereço não muda.
    const endereco = [new URLSearchParams("aba=lidos"), () => {}]
    return {useNavigationType: () => "PUSH", useSearchParams: () => endereco}
}, {virtual: true})
jest.mock('react-toastify', () => ({toast: {success: jest.fn(), error: jest.fn(), info: jest.fn(), warning: jest.fn()}}))

const obra = id => ({
    id, nome: `Obra ${id}`, veredito: "masculino", demografia: [], limites: [0.3, 0.7], prob_leitores: 0.1,
    prob_publico_feminino: 0.1, prob_protagonista_feminina: 0.1, afinidade: 90, biblioteca: null, sinopse: "Texto.",
    motivo: {pontos_fortes: ["School"], parecida_com: "X", lida_com: null}
})

const DESLIGADA = {ligada: false, senha: null, endereco: null, ultima: null, trabalhando: false, erro: null, faltam_no_app: 0, biblioteca: "1"}

/** Troca de tela como as rotas fazem: desmonta uma e monta a outra. */
const App = ({ tela }) => <StrictMode><ProvedorMemoria>{tela}</ProvedorMemoria></StrictMode>
const outra = <p>Outra tela</p>

beforeEach(() => {
    sessionStorage.clear()
    let n = 0
    sortearObras.mockReset().mockImplementation(async () => ({obras: [obra(++n)], generos: ["Comedy"], total: 9, restantes: 9, criterio: "x"}))
    adicionarNaBiblioteca.mockReset().mockResolvedValue({biblioteca: "pagina"})
    buscarSincronizacao.mockReset().mockResolvedValue(DESLIGADA)
})

test("sair e voltar mantém o sorteio, os filtros e a obra adicionada", async () => {
    const { rerender } = render(<App tela={<Sortear/>}/>)
    await screen.findByText("Obra 1")
    fireEvent.change(screen.getByLabelText("Tipo"), {target: {value: "manhwa"}})
    fireEvent.click(screen.getByText("Adicionar à biblioteca"))
    await screen.findByText("Na biblioteca")

    rerender(<App tela={outra}/>)
    expect(screen.queryByText("Obra 1")).toBeNull()
    rerender(<App tela={<Sortear/>}/>)

    expect(screen.getByText("Obra 1")).toBeTruthy()
    expect(screen.getByLabelText("Tipo").value).toBe("manhwa")
    expect(screen.getByText("Na biblioteca")).toBeTruthy()
    expect(sortearObras).toHaveBeenCalledTimes(1)
})

test("sair durante o sorteio não dispara outro", async () => {
    let responder
    sortearObras.mockImplementation(() => new Promise(r => { responder = r }))
    const { rerender } = render(<App tela={<Sortear/>}/>)
    await waitFor(() => expect(sortearObras).toHaveBeenCalledTimes(1))
    rerender(<App tela={outra}/>)
    rerender(<App tela={<Sortear/>}/>)
    await act(async () => responder({obras: [obra(7)], generos: [], total: 1, restantes: 1, criterio: "x"}))
    expect(screen.getByText("Obra 7")).toBeTruthy()
    expect(sortearObras).toHaveBeenCalledTimes(1)
})

test("sortear de novo não repete obras, e dá para voltar ao anterior", async () => {
    render(<App tela={<Sortear/>}/>)
    await screen.findByText("Obra 1")
    fireEvent.click(screen.getByText("Sortear", {selector: "button"}))
    await screen.findByText("Obra 2")
    expect(sortearObras.mock.calls[1][0].excluir).toBe("1")
    fireEvent.click(screen.getByLabelText("Sorteio anterior"))
    expect(screen.getByText("Obra 1")).toBeTruthy()
    fireEvent.click(screen.getByLabelText("Próximo sorteio"))
    expect(screen.getByText("Obra 2")).toBeTruthy()
    expect(screen.getByLabelText("Próximo sorteio").getAttribute("aria-disabled")).toBe("true")
})

test("um erro não apaga o sorteio que está na tela", async () => {
    render(<App tela={<Sortear/>}/>)
    await screen.findByText("Obra 1")
    sortearObras.mockResolvedValue({erro: "falhou"})
    fireEvent.click(screen.getByText("Sortear", {selector: "button"}))
    await waitFor(() => expect(screen.getByText("Sortear", {selector: "button"}).disabled).toBe(false))
    expect(screen.getByText("Obra 1")).toBeTruthy()
})

test("o texto digitado continua ao voltar", () => {
    const { rerender } = render(<App tela={<Texto/>}/>)
    fireEvent.change(screen.getByRole("textbox"), {target: {value: "Minha sinopse"}})
    rerender(<App tela={outra}/>)
    rerender(<App tela={<Texto/>}/>)
    expect(screen.getByRole("textbox").value).toBe("Minha sinopse")
})

test("avisa quando os filtros não são os do sorteio na tela", async () => {
    render(<App tela={<Sortear/>}/>)
    await screen.findByText("1 obra sorteada entre 9")
    const caixa = screen.getByLabelText("Ocultar voltadas a mulheres")
    fireEvent.click(caixa)
    expect(screen.getByText("Os filtros mudaram. Sorteie para aplicar.")).toBeTruthy()
    fireEvent.click(caixa)
    expect(screen.getByText("1 obra sorteada entre 9")).toBeTruthy()
})

test("sem resposta do servidor, dá para tentar de novo", async () => {
    sortearObras.mockResolvedValueOnce({erro: "Servidor desligado."})
    render(<App tela={<Sortear/>}/>)
    fireEvent.click(await screen.findByText("Tentar de novo"))
    expect(await screen.findByText("Obra 1")).toBeTruthy()
})

test("sair durante o insight não gasta outro pedido", async () => {
    HTMLDialogElement.prototype.showModal = jest.fn()
    HTMLDialogElement.prototype.close = jest.fn()
    let responder
    buscarInsight.mockReset().mockImplementation(() => new Promise(r => { responder = r }))
    const { rerender } = render(<App tela={<Sortear/>}/>)
    fireEvent.click(await screen.findByText("Insight de IA"))
    rerender(<App tela={outra}/>)
    rerender(<App tela={<Sortear/>}/>)
    fireEvent.click(screen.getByText("Insight de IA"))
    expect(screen.getByText(/Lendo sobre a obra/)).toBeTruthy()
    await act(async () => responder({ia: null, numeros: null, historico: {favor: [], contra: []}}))
    expect(screen.getByText("No seu histórico")).toBeTruthy()
    expect(buscarInsight).toHaveBeenCalledTimes(1)
})

test("limpar a lista pode ser desfeito, e o erro leva ao campo", async () => {
    listarObras.mockReset().mockResolvedValue({status: true, obras: [{...obra(5), tags_filtradas: []}], nao_encontradas: [], falhas: []})
    render(<App tela={<Filtro/>}/>)
    fireEvent.click(screen.getByText("Filtrar"))
    const campo = screen.getByRole("textbox")
    expect(document.activeElement).toBe(campo)
    expect(campo.getAttribute("aria-describedby")).toBe(screen.getByRole("alert").id)

    fireEvent.change(campo, {target: {value: "Obra 5"}})
    fireEvent.click(screen.getByText("Filtrar 1 obra"))
    await screen.findByText("1 obra para ler")
    fireEvent.change(campo, {target: {value: "Obra 5\nOutra"}})
    expect(screen.getByText("A lista mudou. Filtre de novo para atualizar.")).toBeTruthy()

    fireEvent.click(screen.getByText("Limpar"))
    expect(campo.value).toBe("")
    render(toast.info.mock.lastCall[0]({closeToast: () => {}}))
    fireEvent.click(screen.getByText("Desfazer"))
    expect(campo.value).toBe("Obra 5\nOutra")
    expect(screen.getByText("1 obra para ler")).toBeTruthy()
})

test("Filtrar só oculta o que o servidor reprovou", async () => {
    const mulheres = {veredito: "feminino", origem_veredito: "texto", tags_filtradas: []}
    listarObras.mockReset().mockResolvedValue({status: true, nao_encontradas: [], falhas: [],
        obras: [{...obra(5), ...mulheres, reprovada: true}, {...obra(6), ...mulheres, reprovada: false}]})
    render(<App tela={<Filtro/>}/>)
    fireEvent.change(screen.getByRole("textbox"), {target: {value: "Obra 5\nObra 6"}})
    fireEvent.click(screen.getByText("Filtrar 2 obras"))
    await screen.findByText("1 obra para ler")
    fireEvent.click(screen.getByLabelText("Ocultar voltadas a mulheres"))
    expect(screen.getByText("2 obras para ler")).toBeTruthy()
})

test("a porcentagem fala do lado do veredito", () => {
    const { rerender } = render(<Regua analise={{...obra(1), prob_leitores: 0.01}}/>)
    expect(screen.getByText(/99% de chance de ser para homens/)).toBeTruthy()
    rerender(<Regua analise={{...obra(1), veredito: "feminino", prob_leitores: 0.999}}/>)
    expect(screen.getByText(/99% de chance de ser para mulheres/)).toBeTruthy()
    rerender(<Regua analise={{...obra(1), veredito: "incerto", prob_leitores: 0.45}}/>)
    expect(screen.getByText(/55% de chance de ser para homens/)).toBeTruthy()
})

test("a análise mostra que está em andamento e avisa quando o texto muda", async () => {
    let responder
    classificarTexto.mockReset().mockImplementation(() => new Promise(r => { responder = r }))
    render(<App tela={<Texto/>}/>)
    const campo = screen.getByRole("textbox")
    fireEvent.change(campo, {target: {value: "Uma sinopse"}})
    fireEvent.click(screen.getByText("Analisar"))
    expect(screen.getByText("Analisando…").disabled).toBe(true)
    await act(async () => responder({resultado: obra(1)}))
    expect(screen.queryByText(/O texto mudou/)).toBeNull()
    fireEvent.change(campo, {target: {value: "Outra sinopse"}})
    expect(screen.getByText(/O texto mudou/)).toBeTruthy()
})

test("as capas viram em ordem só quando o sorteio acabou de chegar", async () => {
    let n = 0
    sortearObras.mockImplementation(async () => ({
        obras: [1, 2].map(() => ({...obra(++n), imagem_capa: `https://exemplo.test/${n}.jpg`})), generos: [], total: 9, restantes: 9, criterio: "x"
    }))
    const estados = () => screen.getAllByRole("article").map(a => a.dataset.virar)
    const { rerender } = render(<App tela={<Sortear/>}/>)
    await screen.findByText("Obra 1")
    expect(estados()).toEqual(["verso", "verso"])
    // A segunda imagem chega antes, mas espera a primeira.
    fireEvent.load(screen.getByAltText("Capa de Obra 2"))
    expect(estados()).toEqual(["verso", "verso"])
    fireEvent.load(screen.getByAltText("Capa de Obra 1"))
    expect(estados()).toEqual(["frente", "frente"])

    fireEvent.click(screen.getByRole("button", {name: "Sortear"}))
    await screen.findByText("Obra 3")
    expect(estados()).toEqual(["verso", "verso"])
    await waitFor(() => expect(estados()).toEqual(["frente", "frente"]), {timeout: 2000})

    rerender(<App tela={outra}/>)
    rerender(<App tela={<Sortear/>}/>)
    expect(estados()).toEqual([undefined, undefined])
})

test("a escolha entre grade e lista é lembrada", async () => {
    listarBiblioteca.mockReset().mockResolvedValue({obras: [{...obra(1), aba: "lidos", letra: "A"}]})
    const { rerender } = render(<App tela={<Biblioteca/>}/>)
    fireEvent.click(await screen.findByRole("button", {name: /lista/i}))
    rerender(<App tela={outra}/>)
    rerender(<App tela={<Biblioteca/>}/>)
    expect(screen.getByRole("button", {name: /lista/i}).getAttribute("aria-pressed")).toBe("true")
})

test("a lista se atualiza sozinha quando chega algo do celular", async () => {
    listarBiblioteca.mockReset().mockResolvedValueOnce({obras: [{...obra(1), estado: "lidos"}]})
        .mockResolvedValue({obras: [{...obra(2), estado: "lidos"}]})
    render(<ProvedorMemoria><Biblioteca/></ProvedorMemoria>)
    await screen.findByText("Obra 1")
    buscarSincronizacao.mockResolvedValue({...DESLIGADA, biblioteca: "2"})
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")) })
    expect(await screen.findByText("Obra 2")).toBeTruthy()
    // Sem mudança, não busca de novo.
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")) })
    expect(listarBiblioteca).toHaveBeenCalledTimes(2)
})

test("se só o sorteio falhar, a página diz que a biblioteca foi atualizada", async () => {
    listarBiblioteca.mockReset().mockResolvedValue({obras: [{...obra(1), estado: "lidos"}]})
    atualizarBiblioteca.mockResolvedValue({atualizada: true, aviso: "Falta o catálogo"})
    render(<ProvedorMemoria><Biblioteca/></ProvedorMemoria>)
    await screen.findByText("Obra 1")
    toast.error.mockClear()
    fireEvent.click(screen.getByRole("button", {name: /backup/i}))
    await waitFor(() => expect(toast.warning).toHaveBeenCalledWith("Falta o catálogo"))
    expect(toast.success).toHaveBeenCalledWith("Biblioteca atualizada.")
    expect(toast.error).not.toHaveBeenCalled()
})

test("ligar a sincronização mostra o endereço, a senha e o que falta no Mihon", async () => {
    HTMLDialogElement.prototype.showModal = jest.fn()
    HTMLDialogElement.prototype.close = jest.fn()
    listarBiblioteca.mockReset().mockResolvedValue({obras: []})
    ligarSincronizacao.mockReset().mockResolvedValueOnce({erro: "Porta em uso."}).mockResolvedValue({
        ...DESLIGADA, ligada: true, senha: "ABCD-EFGH", endereco: "http://192.168.0.2:5001", ultima: 1766500000, faltam_no_app: 2})
    render(<App tela={<Biblioteca/>}/>)
    fireEvent.click(await screen.findByText("Sincronizar com o Mihon"))
    const botao = screen.getByText("Ligar sincronização")
    fireEvent.click(botao)
    expect(await screen.findByText("Porta em uso.")).toBeTruthy()
    fireEvent.click(botao)
    expect(await screen.findByText("ABCD-EFGH")).toBeTruthy()
    expect(screen.getByText("http://192.168.0.2:5001")).toBeTruthy()
    expect(screen.getByText(/2 obras esperam para entrar no Mihon/)).toBeTruthy()
    expect(botao.textContent).toBe("Desligar")
    expect(screen.queryByText("Porta em uso.")).toBeNull()
})

test("obra que saiu do Mihon pode ser removida e devolvida", async () => {
    HTMLDialogElement.prototype.showModal = jest.fn()
    HTMLDialogElement.prototype.close = jest.fn()
    listarBiblioteca.mockReset().mockResolvedValue({obras: [{...obra(3), estado: "lidos", origem: "fora_do_mihon", id_anilist: 3}]})
    mudarForaDoMihon.mockReset().mockResolvedValue({guardada: false})
    render(<App tela={<Biblioteca/>}/>)
    fireEvent.click(await screen.findByText("Obra 3"))
    expect(screen.getByText(/Esta obra saiu do Mihon/)).toBeTruthy()
    fireEvent.click(screen.getByText("Remover da biblioteca"))
    await waitFor(() => expect(screen.queryByText("Obra 3")).toBeNull())
    expect(mudarForaDoMihon.mock.lastCall).toEqual([expect.objectContaining({nome: "Obra 3"}), false])
    render(toast.info.mock.lastCall[0]({closeToast: () => {}}))
    await act(async () => { fireEvent.click(screen.getByText("Desfazer")) })
    expect(mudarForaDoMihon.mock.lastCall[1]).toBe(true)
})
