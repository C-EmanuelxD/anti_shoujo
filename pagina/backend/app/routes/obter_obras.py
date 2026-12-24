from flask import Blueprint, jsonify, request
from api.obras_request import obra_request
from services.analise import apresentar, minha_biblioteca, veredito

obras_bp = Blueprint('obras', __name__)

MAX_NOMES = 50
MAX_CARACTERES = 20000


@obras_bp.route('/obras', methods=['GET'])
def getObras():
    """Busca as obras e devolve todas, com a análise. Quem oculta é a página."""
    linhas = (request.args.get('nomes') or '').splitlines()
    nomes = list(dict.fromkeys(n.strip() for n in linhas if n.strip()))
    if len(nomes) > MAX_NOMES:
        return jsonify({'erro': f'Envie no máximo {MAX_NOMES} nomes por vez.'}), 400

    encontradas, nao_encontradas, falhas = {}, [], []
    for nome in nomes:
        try:
            dados, status = obra_request(nome)
        except Exception as e:
            print(f"Falha ao buscar {nome}: {e}")
            status = 500
        if status == 200:
            encontradas[dados['id']] = dados
        elif status == 404:
            nao_encontradas.append(nome)
        else:
            falhas.append(nome)

    guardadas = minha_biblioteca.situacoes()
    return jsonify({
        'obras': [{**o, 'biblioteca': guardadas.get(o['id'])} for o in apresentar(list(encontradas.values()))],
        'nao_encontradas': nao_encontradas,
        'falhas': falhas,
    })


@obras_bp.route('/classificar', methods=['POST'])
def postClassificar():
    corpo = request.get_json(silent=True)
    texto = corpo.get('texto') if isinstance(corpo, dict) else None
    if not isinstance(texto, str) or not texto.strip():
        return jsonify({'erro': 'Envie um texto não vazio.'}), 400
    if len(texto) > MAX_CARACTERES:
        return jsonify({'erro': f'O texto passa de {MAX_CARACTERES} caracteres.'}), 400
    return jsonify(veredito.da_sinopse(texto))
