# Anti Shoujo

Ajuda a achar romances (mangás, manhwas e manhuas) voltados a homens. Lê uma
sinopse em português ou inglês e estima, separadamente, a chance de o romance ser
**voltado a mulheres** e de ter **protagonista feminina**. Também sorteia obras
pelo seu gosto e organiza sua biblioteca do Mihon.

## Estrutura
- `src/`: coleta, limpeza, treino e previsão
- `pagina/backend/`: API em Flask
- `pagina/frontend/`: página em React
- `modelos/`: modelo treinado e `metricas.json`
- `data/`: criada no uso, fora do repositório. `biblioteca.db` (SQLite) guarda sua biblioteca, as notas, a sincronização e o histórico de mudanças; o resto são dados coletados
- `mihon_data/`: backups do Mihon (`.tachibk`), fora do repositório. Não publique: o backup pode conter dados de login das fontes
- `tests/`: testes automáticos

## Instalar
Precisa de Python 3.12 e Node 22.

```powershell
git clone https://github.com/C-EmanuelxD/anti_shoujo
cd anti_shoujo
python -m venv venv
venv\Scripts\pip install -r requirements.txt
mkdir data, mihon_data
cd pagina\frontend
npm install
```
Na primeira análise, o modelo de linguagem `multilingual-e5-small` é baixado da
Hugging Face. "Filtrar obras" e "Analisar sinopse" já funcionam assim. "Sortear"
precisa de um backup do Mihon e dos passos da seção Sorteio.

## Usar a página
Em dois terminais, a partir desta pasta:

```powershell
venv\Scripts\python pagina\backend\app\app.py
```
```powershell
cd pagina\frontend
npm start
```

## Sorteio (aba "Sortear")
Aprende com as categorias do Mihon: S, A, B, C e D são notas, e `droped hard` é
sempre a pior. Para atualizar, exporte um backup no Mihon, copie para
`mihon_data/` e clique em "Atualizar com backup do Mihon", na aba Biblioteca.

Na primeira vez, ou para buscar obras novas na AniList (apague antes os
arquivos `candidatas_*` de `data/cache`):
```powershell
venv\Scripts\python src\biblioteca.py
venv\Scripts\python src\candidatas.py
venv\Scripts\python src\leitores.py     # opcional; ~12 min, recomeça do zero
venv\Scripts\python src\publico.py      # público de cada obra; precisa de leitores.npz
venv\Scripts\python src\gosto.py
```
`leitores.py` coleta notas públicas de leitores da AniList, sem gravar nomes nem IDs.
O sorteio então faz uma votação por posição entre o seu perfil, o que os mesmos
leitores leem e a nota da AniList. `gosto.py` só usa a votação se ela superar o
perfil sozinho na validação. Sem `data/leitores.npz`, vale o perfil.

O sorteio, os filtros e os textos digitados continuam ao trocar de tela ou recarregar a página, até fechar a aba do navegador (`utils/memoria.js`).

Visual da página:
- Cores, tamanhos e tempos de animação ficam em `pagina/frontend/src/index.css`.
- Ícones: Phosphor, reunidos em `src/utils/icones.js`. Para usar um novo, acrescente uma linha ali.
- As capas só viram em um sorteio novo. Com "reduzir movimento" ligado no sistema, elas aparecem direto.

## Sincronizar com o Mihon
Troca dados com uma versão adaptada do Mihon, sem exportar backup. **O app ainda
não existe**: por enquanto só o lado da página está pronto.

1. Na aba Biblioteca, abra "Sincronizar com o Mihon" e ligue. Vem desligada.
2. Se o Windows perguntar, permita o Python só em redes privadas.
3. No app, digite o endereço e a senha que aparecem na janela.

- **Do Mihon para a página:** obras, categorias e capítulos lidos. A lista se atualiza sozinha.
- **Da página para o Mihon:** o que você adicionar aqui, em "a ler".
- O que sair do Mihon continua na página, com a nota, até você remover.
- Um envio com menos da metade das obras ou das notas é recusado, a menos que o app confirme.
- Um backup mais antigo que a última sincronização é ignorado.
- Cada mudança de nota, entrada ou saída fica anotada na tabela `historico` do banco. Ela ainda não aparece na página.
- O PC precisa estar ligado, com a página aberta no terminal, e no mesmo Wi-Fi. A conexão não é
  criptografada: use só em redes de confiança.

### Formato usado pelo app
Porta 5001, com `Authorization: Bearer <senha>`. `GET /sincronizar` testa a conexão; `POST /sincronizar` envia a biblioteca **inteira**, com o histórico:
```json
{"versao": 1, "obras": [{"titulo": "...", "descricao": "...", "generos": ["..."], "categorias": ["S"],
  "na_biblioteca": true, "id_anilist": null, "capitulos_lidos": 12}]}
```
A resposta traz `para_adicionar`: `id_anilist`, `titulo`, `titulos` (para a busca nas fontes), `pais`, `capa` e `categoria`.
Ao adicionar uma delas, o app deve passar a enviá-la com o mesmo `id_anilist`; é assim que a página sabe que ela chegou.
Erros: 400 dados inválidos, 401 senha, 409 queda suspeita (reenvie com `"confirmar": true` se a pessoa confirmar).

## De onde vem o veredito de uma obra
A regra fica em `src/veredito.py` e vale para todas as telas:
1. Demografia oficial, da AniList ou da base `obter_base_mangas`.
2. Quem lê a obra (`data/publico.json`, gerado por `src/publico.py`).
3. A sinopse, quando não há nenhum dos dois. É o caso de "Analisar sinopse".

Fora do romance, a sinopse sozinha é só um palpite: a obra aparece com aviso, mas não é ocultada.

### Gemini (opcional)
Com `GEMINI_API_KEY=...` no arquivo `.env` da raiz, o Gemini também lê a sinopse
nos casos do item 3, e o resultado é somado ao do nosso modelo. Sem chave, sem
internet ou sem cota, a página segue só com o nosso.
- Só a sinopse é enviada. No plano gratuito, o Google pode usar esse conteúdo.
- O `.env` nunca deve ser publicado.
- Ao retreinar o classificador, refaça o ajuste: `venv\Scripts\python src\leitura_gemini.py`.

A base é opcional e só é lida. Por padrão, o programa a procura ao lado desta
pasta; para usar outro lugar, defina `BASE_MANGAS` com a pasta `catalogo`.

### Insight de IA
O botão "Insight de IA" aparece nos cards e nos detalhes da Biblioteca (`src/insight.py`):
- **Como é** e **O que dizem**: texto do Gemini, só com a sinopse, as tags e até 4 resenhas da AniList. Sem resenha, a página avisa e não mostra opiniões.
- **Quem começa, continua?**: porcentagem de leitores da AniList que largaram, sem IA.
- **No seu histórico**: temas que você costuma amar ou largar, calculado no computador. As notas não são enviadas.

Cada obra nova gasta um pedido da cota gratuita; reabrir a mesma obra usa o cache.

## Classificar pelo terminal
```powershell
venv\Scripts\python src\classificador.py "cole a sinopse aqui"
```

## Refazer o modelo
```powershell
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python src\monta_dataset.py   # ~15 min; retoma de onde parou
venv\Scripts\python src\pre_proc.py
venv\Scripts\python src\treino.py
venv\Scripts\python -m pytest tests
```
Para baixar dados novos, apague `data/cache` antes da coleta.

## Licença
Copyright 2025-2026 C-EmanuelxD. Código sob a [Apache License 2.0](LICENSE), a mesma do Mihon.
Sinopses, capas e nomes das obras pertencem aos seus autores.
