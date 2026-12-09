PYTHON := $(shell [ -x .venv-qvac/bin/python ] && echo .venv-qvac/bin/python || echo python3)

.PHONY: datos modelo plan api test evaluar-ia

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

evaluar-ia:  ## evalúa las 10 preguntas con QVAC real
	$(PYTHON) scripts/evaluar_ia.py
