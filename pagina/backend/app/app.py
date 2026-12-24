import os

from flask import Flask
from flask_cors import CORS
from routes.biblioteca import biblioteca_bp
from routes.insight import insight_bp
from routes.obter_obras import obras_bp
from routes.sincronizacao import sincronizacao_bp
from routes.sorteio import sorteio_bp
from services import servidor_celular
from services.analise import classificar, sincronizacao

app = Flask(__name__)

# Só a própria página lê as respostas. Sem isto, qualquer site aberto no navegador
# veria a biblioteca e a senha da sincronização.
CORS(app, origins=[r"http://(localhost|127\.0\.0\.1):\d+$"])
app.config["TRUSTED_HOSTS"] = ["localhost", "127.0.0.1"]

app.register_blueprint(obras_bp, url_prefix='/')
app.register_blueprint(sorteio_bp, url_prefix='/')
app.register_blueprint(biblioteca_bp, url_prefix='/')
app.register_blueprint(insight_bp, url_prefix='/')
app.register_blueprint(sincronizacao_bp, url_prefix='/')

if __name__ == '__main__':
    # O modo debug abre dois processos; só o que atende precisa do modelo.
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        classificar("Aquecimento: carrega o modelo antes da primeira visita, para a página responder rápido desde o início.")
        if sincronizacao.config()["ligada"]:
            try:
                servidor_celular.abrir()
            except OSError as e:
                print(f"Sincronização com o celular indisponível: {e}")
        sincronizacao.retomar()
    app.run(debug=True)