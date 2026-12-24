from flask import Blueprint, jsonify
from services.analise import insight

insight_bp = Blueprint('insight', __name__)


@insight_bp.route('/insight/<int:id_obra>', methods=['GET'])
def getInsight(id_obra):
    try:
        dados = insight.montar(id_obra)
    except Exception as e:
        print(f"Falha no insight de {id_obra}: {e}")
        return jsonify({'erro': 'Não foi possível buscar os dados na AniList. Tente de novo.'}), 502
    if dados is None:
        return jsonify({'erro': 'Obra não encontrada na AniList.'}), 404
    return jsonify(dados)
