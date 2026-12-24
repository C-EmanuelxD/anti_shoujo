from flask import Blueprint, jsonify, request
from services import servidor_celular
from services.analise import sincronizacao

sincronizacao_bp = Blueprint('sincronizacao', __name__)


def _situacao():
    dados = sincronizacao.situacao()
    if dados['ligada'] and not servidor_celular.aberto():
        dados['erro'] = 'A conexão com o celular não abriu. Desligue e ligue de novo.'
    return jsonify({**dados, 'endereco': servidor_celular.endereco() if dados['ligada'] else None})


@sincronizacao_bp.route('/sincronizacao', methods=['GET'])
def getSincronizacao():
    return _situacao()


@sincronizacao_bp.route('/sincronizacao', methods=['POST'])
def postSincronizacao():
    corpo = request.get_json(silent=True)
    ligada = corpo.get('ligada') if isinstance(corpo, dict) else None
    if type(ligada) is not bool:
        return jsonify({'erro': 'Diga se a sincronização deve ficar ligada.'}), 400
    try:
        servidor_celular.abrir() if ligada else servidor_celular.fechar()
    except OSError as e:
        return jsonify({'erro': str(e)}), 500
    sincronizacao.ligar(ligada)
    return _situacao()


@sincronizacao_bp.route('/sincronizacao/senha', methods=['POST'])
def postSenha():
    # Exigir JSON impede que um formulário de outro site troque a senha.
    if not request.is_json:
        return jsonify({'erro': 'Pedido inválido.'}), 400
    sincronizacao.trocar_senha()
    return _situacao()
