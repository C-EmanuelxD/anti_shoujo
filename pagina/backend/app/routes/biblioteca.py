from flask import Blueprint, jsonify, request
from models.obraModel import Obra
from services.analise import biblioteca, minha_biblioteca

biblioteca_bp = Blueprint('biblioteca', __name__)


@biblioteca_bp.route('/biblioteca', methods=['GET'])
def getBiblioteca():
    obras = []
    for n, item in enumerate(minha_biblioteca.listar()):
        # Sem ligação com a AniList, só há os dados do próprio Mihon.
        bruta = item['anilist'] or {'id': None, 'description': item['descricao']}
        obras.append({
            **Obra.transformarDict(bruta).getObra(), 'chave': n, 'nome': item['titulo'], 'id_anilist': item['id_anilist'],
            'estado': item['estado'], 'letra': item['letra'], 'origem': item['origem'],
            'capitulos_lidos': item['capitulos_lidos'],
        })
    return jsonify({'obras': obras})


@biblioteca_bp.route('/biblioteca', methods=['POST'])
def postBiblioteca():
    corpo = request.get_json(silent=True)
    id_obra = corpo.get('id') if isinstance(corpo, dict) else None
    if type(id_obra) is not int or id_obra <= 0:
        return jsonify({'erro': 'Obra inválida.'}), 400
    try:
        if not minha_biblioteca.adicionar(id_obra):
            return jsonify({'erro': 'Obra não encontrada na AniList.'}), 404
    except Exception as e:
        print(f"Falha ao adicionar {id_obra}: {e}")
        return jsonify({'erro': 'Não foi possível adicionar. Tente de novo.'}), 502
    return jsonify({'biblioteca': minha_biblioteca.situacoes()[id_obra]})


@biblioteca_bp.route('/biblioteca/fora_do_mihon', methods=['POST'])
def postForaDoMihon():
    """Tira da página, ou devolve, uma obra que já tinha saído do Mihon."""
    corpo = request.get_json(silent=True)
    corpo = corpo if isinstance(corpo, dict) else {}
    titulo, guardar = corpo.get('titulo'), corpo.get('guardar')
    if not isinstance(titulo, str) or type(guardar) is not bool or type(corpo.get('id_anilist')) not in (int, type(None)):
        return jsonify({'erro': 'Obra inválida.'}), 400
    if not biblioteca.mudar_fora_do_mihon(titulo, corpo.get('id_anilist'), guardar):
        return jsonify({'erro': 'Esta obra não está mais entre as que saíram do Mihon.'}), 404
    return jsonify({'guardada': guardar})


@biblioteca_bp.route('/biblioteca/<int:id_obra>', methods=['DELETE'])
def deleteBiblioteca(id_obra):
    if not minha_biblioteca.remover(id_obra):
        return jsonify({'erro': 'Só dá para remover obras adicionadas pela página.'}), 404
    return jsonify({'removida': True})
