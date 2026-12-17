import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, ConfigDict, Field

from agents.base import extraer_texto
from config import Settings
from state import estado_inicial

logger = logging.getLogger("orquestador")

MAX_PREGUNTA = 1000
LIMITE_LANGGRAPH = 25


class PasoTraza(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodo: str
    detalle: str
    ms: float = Field(ge=0)


class Resultado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pregunta: str
    respuesta: str
    terminado: bool
    validada: bool
    observaciones: str
    pasos: list[PasoTraza]
    decisiones: list[dict[str, Any]]
    aportes: list[dict[str, Any]]
    validaciones: list[dict[str, Any]]


def validar_pregunta(pregunta: str) -> str:
    pregunta = pregunta.strip()
    if not pregunta:
        raise ValueError("La pregunta está vacía")
    if len(pregunta) > MAX_PREGUNTA:
        raise ValueError(f"La pregunta no puede superar {MAX_PREGUNTA} caracteres; se recibieron {len(pregunta)}")
    return pregunta


def describir_cambio(nodo: str, cambios: dict[str, Any]) -> str:
    if nodo == "supervisor":
        decision = cambios["decisiones"][-1]
        return f"decide {decision['siguiente']}: {decision['motivo']}"
    if nodo in ("investigador", "analista"):
        return cambios["aportes"][-1]["resultado"]
    if nodo == "sintesis":
        return extraer_texto(cambios["messages"][-1])
    validacion = cambios["validaciones"][-1]
    return ("aprobada" if validacion["aprobada"] else "rechazada") + (
        f": {validacion['observaciones']}" if validacion["observaciones"] else ""
    )


async def consultar(grafo: CompiledStateGraph, pregunta: str) -> Resultado:
    pregunta = validar_pregunta(pregunta)
    recursion_limit = (grafo.config or {}).get("recursion_limit", LIMITE_LANGGRAPH)
    pasos: list[PasoTraza] = []
    acumulado: dict[str, Any] = {"aportes": [], "decisiones": [], "validaciones": []}
    respuesta = ""
    validada = False
    observaciones = ""
    terminado = True
    inicio = anterior = time.perf_counter()
    try:
        async for actualizacion in grafo.astream(estado_inicial(pregunta), stream_mode="updates"):
            ahora = time.perf_counter()
            ms = round((ahora - anterior) * 1000, 1)
            anterior = ahora
            for nodo, cambios in actualizacion.items():
                logger.info("Nodo %s: %.0f ms", nodo, ms)
                pasos.append(PasoTraza(nodo=nodo, detalle=describir_cambio(nodo, cambios), ms=ms))
                for clave in acumulado:
                    acumulado[clave].extend(cambios.get(clave, []))
                for mensaje in cambios.get("messages", []):
                    if isinstance(mensaje, AIMessage):
                        respuesta = extraer_texto(mensaje)
                if nodo == "validacion":
                    validada = cambios["validada"]
                    observaciones = cambios["observaciones"]
    except GraphRecursionError:
        logger.error("Se alcanzó el límite de %d pasos del grafo", recursion_limit)
        terminado = False
        aviso = f"No pude completar la consulta: se alcanzó el límite de {recursion_limit} pasos del grafo."
        respuesta = f"{aviso}\nÚltima respuesta parcial: {respuesta}" if respuesta else aviso
    logger.info("Consulta en %.0f ms con %d pasos del grafo", (time.perf_counter() - inicio) * 1000, len(pasos))
    return Resultado(
        pregunta=pregunta,
        respuesta=respuesta,
        terminado=terminado,
        validada=validada,
        observaciones=observaciones,
        pasos=pasos,
        **acumulado,
    )


def armar_traza(resultado: Resultado, modelo: str, origen: str, settings: Settings) -> dict[str, Any]:
    return {
        "generada": datetime.now().isoformat(timespec="seconds"),
        "modelo": modelo,
        "origen": origen,
        "configuracion": settings.model_dump(),
        **resultado.model_dump(),
    }


def guardar_traza(traza: dict[str, Any], ruta: Path) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(traza, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
