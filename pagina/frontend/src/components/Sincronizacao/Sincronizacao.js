import { useState } from 'react'

import { ligarSincronizacao, trocarSenhaSincronizacao } from '../../API/obrasApi'
import { ArrowClockwiseIcon } from '../../utils/icones'
import Janela from '../Janela/Janela'
import styles from './sincronizacao.module.css'

const HORARIO = new Intl.DateTimeFormat("pt-BR", {dateStyle: "short", timeStyle: "short"})

function andamento({ trabalhando, ultima, faltam_no_app: faltam }){
    if(trabalhando) return "Atualizando a biblioteca com o que chegou do Mihon…"
    if(!ultima) return "O Mihon ainda não se conectou."
    const quando = `Última sincronização: ${HORARIO.format(new Date(ultima * 1000))}.`
    if(!faltam) return quando
    return `${quando} ${faltam === 1 ? "1 obra espera" : `${faltam} obras esperam`} para entrar no Mihon.`
}

function Sincronizacao({ situacao, aoMudar, aoFechar }){
    const [ocupado, setOcupado] = useState(false)
    const [falha, setFalha] = useState("")
    const { ligada } = situacao

    async function pedir(acao){
        if(ocupado) return
        setOcupado(true)
        const r = await acao()
        setOcupado(false)
        // Com "ligada", o erro faz parte da situação e aparece com ela.
        const falhou = r.erro && !("ligada" in r)
        setFalha(falhou ? r.erro : "")
        if(!falhou) aoMudar(r)
    }

    return (
        <Janela titulo="Sincronizar com o Mihon" aoFechar={aoFechar}>
            <div className={styles.dentro}>
                <p>
                    Suas obras, notas e capítulos lidos vêm do celular, e o que você adicionar aqui entra no Mihon em “a ler”.
                    É preciso usar a versão do Mihon adaptada para esta página, no mesmo Wi-Fi.
                </p>
                {ligada
                    ? <dl className={styles.conexao}>
                        <div><dt>Endereço</dt><dd translate="no">{situacao.endereco || "Sem rede no momento"}</dd></div>
                        <div><dt>Senha</dt><dd translate="no">{situacao.senha}</dd></div>
                    </dl>
                    : <p className={styles.nota}>Ao ligar, o Windows pode perguntar se o Python pode usar a rede. Permita só em redes privadas.</p>}
                <p role="status">{ligada && andamento(situacao)}</p>
                {(falha || situacao.erro) && <p className="erro" role="alert">{falha || situacao.erro}</p>}
                <div className={styles.acoes}>
                    {/* Um botão só, para o foco continuar nele depois do clique. */}
                    <button type="button" className={ligada ? "secundario" : "principal"} aria-disabled={ocupado}
                        onClick={() => pedir(() => ligarSincronizacao(!ligada))}>
                        {ligada ? "Desligar" : "Ligar sincronização"}
                    </button>
                    {ligada && (
                        <button type="button" className="link-botao" aria-disabled={ocupado} onClick={() => pedir(trocarSenhaSincronizacao)}>
                            <ArrowClockwiseIcon size={18} aria-hidden="true"/>Trocar senha
                        </button>
                    )}
                </div>
            </div>
        </Janela>
    )
}

export default Sincronizacao
