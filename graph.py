from typing import Literal, cast

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agents.analyst_agent import crear_analista, crear_nodo_analista
from agents.research_agent import crear_investigador, crear_nodo_investigador
from config import Settings
from state import Destino, EstadoOrquestador
from supervisor import crear_sintesis, crear_supervisor, crear_validacion


def construir_orquestador(modelo: BaseChatModel, settings: Settings | None = None) -> CompiledStateGraph:
    settings = settings or Settings()

    def ruta_supervisor(estado: EstadoOrquestador) -> Literal["investigador", "analista", "sintesis"]:
        return cast(Destino, estado["siguiente"])

    def ruta_validacion(estado: EstadoOrquestador) -> Literal["supervisor", "__end__"]:
        if estado["validada"] or estado["revisiones"] > settings.max_revisiones:
            return END
        return "supervisor"

    grafo = StateGraph(EstadoOrquestador)
    grafo.add_node("supervisor", crear_supervisor(modelo, settings.max_pasos))
    grafo.add_node(
        "investigador", crear_nodo_investigador(crear_investigador(modelo), settings.recursion_especialista)
    )
    grafo.add_node("analista", crear_nodo_analista(crear_analista(modelo), settings.recursion_especialista))
    grafo.add_node("sintesis", crear_sintesis(modelo))
    grafo.add_node("validacion", crear_validacion(modelo))
    grafo.add_edge(START, "supervisor")
    grafo.add_conditional_edges(
        "supervisor",
        ruta_supervisor,
        {"investigador": "investigador", "analista": "analista", "sintesis": "sintesis"},
    )
    grafo.add_edge("investigador", "supervisor")
    grafo.add_edge("analista", "supervisor")
    grafo.add_edge("sintesis", "validacion")
    grafo.add_conditional_edges("validacion", ruta_validacion, {"supervisor": "supervisor", END: END})
    return grafo.compile(name="orquestador").with_config(recursion_limit=settings.recursion_limit)
