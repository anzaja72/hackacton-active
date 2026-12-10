PYTHON := $(shell [ -x .venv-qvac/bin/python ] && echo .venv-qvac/bin/python || echo python3)

.PHONY: datos modelo plan api test publico publicar evaluar-ia ensayo-sin-conexion ajuste-datos ajuste-entrenar ajuste-comparar

datos:       ## limpia data/raw/ -> data/clean/ (componente de limpieza)
	$(PYTHON) -m src.limpieza.procesar

modelo:      ## calcula data/out/resultados_inmuebles.csv/.geojson
	$(PYTHON) -m src.modelo.generar

plan:        ## plan por grupo, indicadores y validación
	$(PYTHON) -m src.plan.generar

api:         ## API + web en http://localhost:8000
	$(PYTHON) -m uvicorn src.api.app:app --port 8000

test:
	$(PYTHON) -m pytest -q

publico:     ## arma sitio_publico/ (vista ciudadana: solo totales por zona y barrio) y lo revisa
	$(PYTHON) -m src.publicacion

publicar:    ## arma la vista ciudadana y la sube a Netlify (NETLIFY_AUTH_TOKEN y NETLIFY_SITE_ID en .env)
	$(PYTHON) -m src.publicacion --subir

evaluar-ia:  ## evalúa las 13 preguntas con QVAC real (mínimo: 80 % del conjunto)
	$(PYTHON) scripts/evaluar_ia.py

ensayo-sin-conexion:  ## dicta, corrige, guarda y explica una visita con QVAC, sin salida a internet
	$(PYTHON) -m scripts.ensayo_sin_conexion

ajuste-datos:     ## experimento LoRA: data/ajuste/train.jsonl y eval.jsonl desde el lote sintético
	$(PYTHON) -m scripts.ajuste_fino datos

ajuste-entrenar:  ## experimento LoRA: ajusta Qwen3 1.7B con QVAC en este equipo (cerca de una hora)
	$(PYTHON) -m scripts.ajuste_fino entrenar

ajuste-comparar:  ## experimento LoRA: 4B actual, 1.7B base y 1.7B con LoRA sobre las mismas preguntas
	$(PYTHON) -m scripts.ajuste_fino comparar
