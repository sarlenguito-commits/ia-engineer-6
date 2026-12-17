import asyncio
import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook, new_output

from graph import construir_orquestador
from main import PREGUNTA_DEMO, mostrar
from modelo_simulado import modelo_demo
from runner import Resultado, consultar

BASE_DIR = Path(__file__).parent
TRAZA = BASE_DIR / "trazas" / "demo.json"
DESTINO = BASE_DIR / "demo.ipynb"


def texto_de(resultado: Resultado) -> str:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        mostrar(resultado)
    return buffer.getvalue()


def celda(codigo: str, salida: str, numero: int) -> nbformat.NotebookNode:
    nueva = new_code_cell(codigo, execution_count=numero)
    nueva.outputs = [new_output("stream", name="stdout", text=salida)]
    return nueva


def cargar_traza(ruta: Path) -> tuple[dict, Resultado]:
    traza = json.loads(ruta.read_text(encoding="utf-8"))
    campos = Resultado.model_fields
    return traza, Resultado.model_validate({k: v for k, v in traza.items() if k in campos})


def describir_decisiones(resultado: Resultado) -> str:
    lineas = [f"paso {d['paso']}: {d['siguiente']:<12} {d['motivo']}" for d in resultado.decisiones]
    lineas += [
        f"validación {v['revision']}: {'aprobada' if v['aprobada'] else 'rechazada'} {v['observaciones']}".rstrip()
        for v in resultado.validaciones
    ]
    return "\n".join(lineas) + "\n"


def armar() -> nbformat.NotebookNode:
    traza, real = cargar_traza(TRAZA)
    simulada = asyncio.run(consultar(construir_orquestador(modelo_demo()), PREGUNTA_DEMO))
    mermaid = construir_orquestador(modelo_demo()).get_graph().draw_mermaid()
    celdas = [
        new_markdown_cell(
            "# Orquestador multi-agente: demostración de la delegación\n\n"
            "Un supervisor reparte una pregunta entre un investigador (busca en los apuntes) y un analista (calcula), "
            "pide la síntesis y la valida contra una rúbrica antes de terminar.\n\n"
            "Las salidas de las celdas de código son las de las corridas reales: la simulada se generó al armar este "
            "notebook y la de Claude sale de `trazas/demo.json`. Para volver a correrlas hace falta el entorno del README "
            "y, para la de Claude, un `.env` con la clave."
        ),
        new_code_cell("import logging\nfrom graph import construir_orquestador\nfrom main import PREGUNTA_DEMO, mostrar\n"
                      "from modelo_simulado import modelo_demo\nfrom runner import consultar\n\nlogging.disable(logging.INFO)"),
        new_markdown_cell("## Topología\n\n```mermaid\n" + mermaid.strip() + "\n```"),
        new_markdown_cell(
            "## 1. Corrida simulada (sin red ni clave)\n\nEl modelo sigue un guion, así que el recorrido es siempre el mismo: "
            "investigador, analista, síntesis y validación."
        ),
        celda(
            "grafo = construir_orquestador(modelo_demo())\nresultado = await consultar(grafo, PREGUNTA_DEMO)\nmostrar(resultado)",
            texto_de(simulada),
            2,
        ),
        new_markdown_cell(
            f"## 2. Corrida real con {traza['modelo']} ({traza['generada'][:10]})\n\n"
            "Acá decide el modelo. El recorrido de esta corrida fue: "
            + ", ".join(d["siguiente"] for d in real.decisiones)
            + ". Otras corridas de la misma pregunta salen distintas; `trazas/demo-tope-de-pasos.json` guarda una con "
            "`MAX_PASOS=2`, en la que el tope fuerza la síntesis sin consultar al modelo."
        ),
        celda(
            "from config import load_llm_settings, load_settings\nfrom models import create_model\n\n"
            "settings = load_settings()\ngrafo = construir_orquestador(create_model(load_llm_settings()), settings)\n"
            "resultado = await consultar(grafo, PREGUNTA_DEMO)\nmostrar(resultado)",
            texto_de(real),
            3,
        ),
        new_markdown_cell("## 3. Decisiones del supervisor y de la validación (corrida real)"),
        celda(
            "for d in resultado.decisiones:\n    print(f\"paso {d['paso']}: {d['siguiente']:<12} {d['motivo']}\")\n"
            "for v in resultado.validaciones:\n    print('validación', v['revision'], 'aprobada' if v['aprobada'] else 'rechazada', v['observaciones'])",
            describir_decisiones(real),
            4,
        ),
    ]
    notebook = new_notebook(cells=celdas)
    notebook.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
    notebook.metadata["language_info"] = {"name": "python"}
    nbformat.validate(notebook)
    return notebook


def main() -> None:
    nbformat.write(armar(), DESTINO)
    print(f"Notebook escrito en {DESTINO}")


if __name__ == "__main__":
    main()
