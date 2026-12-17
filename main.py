import argparse
import asyncio
import io
import logging
import sys
from pathlib import Path

from config import BASE_DIR, ConfigError, load_llm_settings, load_settings
from graph import construir_orquestador
from modelo_simulado import ModeloSimulado, modelo_demo
from models import create_model
from runner import Resultado, armar_traza, consultar, guardar_traza

logger = logging.getLogger("orquestador")

PREGUNTA_DEMO = (
    "Buscá en los apuntes cómo se define el F1-Score y calculalo para un sistema con precisión 0,43 y recall 1,00."
)


def mostrar(resultado: Resultado) -> None:
    print(f"\nUsuario: {resultado.pregunta}")
    for paso in resultado.pasos:
        if paso.nodo == "sintesis":
            continue
        detalle = " ".join(paso.detalle.split())
        print(f"  [{paso.nodo}] {detalle[:200]}")
    print(f"\nRespuesta: {resultado.respuesta}")
    if resultado.validada:
        estado = "aprobada"
    elif not resultado.validaciones:
        estado = "no se llegó a validar"
    else:
        estado = f"NO aprobada ({resultado.observaciones})"
    print(f"Validación: {estado}")


async def correr(pregunta: str, traza: Path | None) -> None:
    settings = load_settings()
    llm = load_llm_settings()
    grafo = construir_orquestador(create_model(llm), settings)
    resultado = await consultar(grafo, pregunta)
    if traza:
        guardar_traza(armar_traza(resultado, llm.model, "corrida real", settings), traza)
        logger.info("Traza guardada en %s", traza)
    mostrar(resultado)


def main() -> int:
    for flujo in (sys.stdout, sys.stderr):
        if isinstance(flujo, io.TextIOWrapper):
            flujo.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description="Orquestador multi-agente de análisis e investigación")
    parser.add_argument("pregunta", nargs="?", default=PREGUNTA_DEMO, help="sin pregunta se corre la demostración")
    parser.add_argument("--traza", type=Path, help="archivo .json donde guardar los pasos")
    parser.add_argument("--mermaid", action="store_true", help="imprime el diagrama del grafo en formato Mermaid y sale")
    parser.add_argument("--simulado", action="store_true", help="corre la demostración sin red ni clave, con un modelo con guion")
    argumentos = parser.parse_args()
    if argumentos.mermaid:
        print(construir_orquestador(ModeloSimulado(responses=[])).get_graph().draw_mermaid())
        return 0
    if argumentos.simulado:
        if argumentos.pregunta != PREGUNTA_DEMO or argumentos.traza:
            logger.error("--simulado corre solo la pregunta de la demostración y no guarda trazas")
            return 1
        grafo = construir_orquestador(modelo_demo())
        mostrar(asyncio.run(consultar(grafo, PREGUNTA_DEMO)))
        return 0
    traza = argumentos.traza
    if traza and not traza.is_absolute():
        traza = BASE_DIR / traza
    try:
        asyncio.run(correr(argumentos.pregunta, traza))
    except (ConfigError, ValueError) as error:
        logger.error("%s", error)
        return 1
    except Exception as error:
        logger.error("No se pudo completar: %s: %s", type(error).__name__, str(error)[:300])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
