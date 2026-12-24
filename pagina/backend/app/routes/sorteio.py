from flask import Blueprint, jsonify, request
from models.obraModel import Obra
from services.analise import (
    analisar_obras, atualizar_biblioteca, biblioteca, carregar_sorteio, minha_biblioteca, montar_se_mudou, nome_exibido,
    sortear,
)

sorteio_bp = Blueprint('sorteio', __name__)

MAX_QUANTIDADE = 10
TIPOS = {'manga': {'JP'}, 'manhwa': {'KR'}, 'manhua': {'CN', 'TW', 'HK'}}


def _ligado(nome):
    return request.args.get(nome, '1') != '0'


def _oculta(obra, ocultar_femininas, filtrar_tags):
    # Fora do romance, o veredito pela sinopse é só um palpite.
    confiavel = obra['origem_veredito'] != 'texto' or 'Romance' in obra['generos']
    return (ocultar_femininas and confiavel and obra['veredito'] == 'feminino') or \
        (filtrar_tags and bool(obra['tags_filtradas']))


def _preparar(brutas):
    obras = [Obra.transformarDict(b) for b in brutas]
    analises = analisar_obras(obras, [dict(b['previsao']) for b in brutas])
    return [{**o.getObra(), **a, 'nome': nome_exibido(b), 'z': b['z'],
             'afinidade': b['afinidade'], 'motivo': b['motivo']}
            for o, a, b in zip(obras, analises, brutas)]


@sorteio_bp.route('/sortear', methods=['GET'])
def getSortear():
    modo = request.args.get('modo', 'novas')
    if modo not in ('novas', 'a_ler'):
        return jsonify({'erro': 'Modo inválido.'}), 400
    tipo = request.args.get('tipo', '')
    if tipo and tipo not in TIPOS:
        return jsonify({'erro': 'Tipo inválido.'}), 400
    try:
        surpresa = min(max(float(request.args.get('surpresa', 0.4)), 0), 1)
        quantidade = min(max(int(request.args.get('quantidade', 3)), 1), MAX_QUANTIDADE)
        excluir = {int(i) for i in request.args.get('excluir', '').split(',') if i}
    except ValueError:
        return jsonify({'erro': 'Parâmetros inválidos.'}), 400
    try:
        if modo == 'a_ler':
            montar_se_mudou()
        dados = carregar_sorteio()
    except FileNotFoundError as e:
        return jsonify({'erro': str(e)}), 503

    genero = request.args.get('genero', '')
    guardadas = minha_biblioteca.situacoes()
    todas = [{**o, 'biblioteca': guardadas.get(o['id'], 'mihon' if modo == 'a_ler' else None)}
             for o in _preparar(dados[modo])]
    if modo == 'novas':
        todas = [o for o in todas if not o['biblioteca']]
    opcoes = [o for o in todas
              if (not genero or genero in o['generos'])
              and (not tipo or o['pais'] in TIPOS[tipo])
              and not _oculta(o, _ligado('ocultar_femininas'), _ligado('filtrar_tags'))]
    restantes = [o for o in opcoes if o['id'] not in excluir]
    return jsonify({
        'obras': sortear(restantes, quantidade, surpresa),
        'restantes': len(restantes),
        'total': len(opcoes),
        'generos': sorted({g for o in todas for g in o['generos']}),
        'criterio': dados['criterio'],
    })


@sorteio_bp.route('/biblioteca/atualizar', methods=['POST'])
def postAtualizar():
    if not biblioteca.atualizando.acquire(blocking=False):
        return jsonify({'erro': 'A biblioteca já está sendo atualizada.'}), 409
    try:
        return jsonify({'atualizada': atualizar_biblioteca()})
    except FileNotFoundError as e:
        return jsonify({'erro': str(e)}), 404
    except Exception as e:
        print(f"Falha ao atualizar a biblioteca: {e}")
        return jsonify({'erro': 'Não foi possível atualizar a biblioteca.'}), 500
    finally:
        biblioteca.atualizando.release()
