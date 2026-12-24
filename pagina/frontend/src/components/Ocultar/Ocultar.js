/** As duas regras de ocultar, iguais em Filtrar obras e Sortear. */
function Ocultar({ femininas, tags, aoMudar }){
    return (
        <div className="opcoes">
            <label className="opcao">
                <input type="checkbox" name="ocultar_femininas" checked={femininas} onChange={e => aoMudar({femininas: e.target.checked})}/>
                Ocultar voltadas a mulheres
            </label>
            <label className="opcao">
                <input type="checkbox" name="filtrar_tags" checked={tags} onChange={e => aoMudar({tags: e.target.checked})}/>
                Aplicar meu filtro de tags
            </label>
        </div>
    )
}

export default Ocultar
