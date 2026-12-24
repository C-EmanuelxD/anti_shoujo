"""Porta separada para o celular, só com a sincronização.

A página roda em modo debug e só atende este computador. Abri-la para a rede
exporia o depurador e a biblioteca; por isso o celular usa outro servidor.
"""
import socket
import threading

from flask import Flask, jsonify, request
from werkzeug.serving import make_server
from services.analise import sincronizacao

PORTA = 5001
MAX_BYTES = 30 * 1024 * 1024
_servidor = None
_trava = threading.Lock()


def criar_app():
    app = Flask("sincronizacao")
    app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES

    @app.before_request
    def conferir_senha():
        tipo, _, senha = request.headers.get("Authorization", "").partition(" ")
        if tipo.lower() != "bearer" or not sincronizacao.senha_confere(senha):
            return jsonify({"erro": "Senha incorreta."}), 401

    @app.get("/sincronizar")
    def testar():
        """O app usa para testar o endereço e a senha."""
        return jsonify({"versao": sincronizacao.VERSAO})

    @app.post("/sincronizar")
    def sincronizar():
        try:
            return jsonify(sincronizacao.receber(request.get_json(silent=True)))
        except ValueError as e:
            return jsonify({"erro": str(e)}), 400
        except sincronizacao.QuedaSuspeita as e:
            return jsonify({"erro": str(e), "confirmar": True}), 409

    @app.errorhandler(413)
    def grande_demais(_):
        return jsonify({"erro": "A biblioteca enviada é grande demais."}), 413

    return app


def _ocupada():
    # No Windows, dois programas conseguem abrir a mesma porta sem erro.
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORTA)) == 0


def abrir():
    global _servidor
    with _trava:
        if _servidor:
            return
        if _ocupada():
            raise OSError(f"A porta {PORTA} já está em uso por outro programa.")
        try:
            _servidor = make_server("0.0.0.0", PORTA, criar_app(), threaded=True)
        except SystemExit:  # é assim que o Werkzeug avisa que não conseguiu abrir
            raise OSError(f"Não foi possível abrir a porta {PORTA}.") from None
        threading.Thread(target=_servidor.serve_forever, daemon=True).start()


def fechar():
    global _servidor
    with _trava:
        if _servidor:
            _servidor.shutdown()
            _servidor.server_close()
            _servidor = None


def aberto():
    return _servidor is not None


def endereco():
    """Endereço deste computador na rede local. Nada é enviado."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 80))
            return f"http://{s.getsockname()[0]}:{PORTA}"
        except OSError:
            return None
