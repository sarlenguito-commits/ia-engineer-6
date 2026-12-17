from typing import Any

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import Field

from supervisor import DecisionSupervisor, Veredicto


class ModeloSimulado(FakeMessagesListChatModel):
    decisiones: list[Any] = Field(default_factory=list)
    veredictos: list[Any] = Field(default_factory=list)
    entradas: list[list[BaseMessage]] = Field(default_factory=list)
    estructuradas: list[tuple[str, Any]] = Field(default_factory=list)

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ModeloSimulado":
        return self

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Runnable[Any, Any]:
        cola = self.decisiones if schema is DecisionSupervisor else self.veredictos

        async def siguiente(entrada: Any) -> Any:
            self.estructuradas.append((schema.__name__, entrada))
            elegido = cola.pop(0)
            if isinstance(elegido, Exception):
                raise elegido
            return elegido

        return RunnableLambda(siguiente)

    def _generate(self, messages: list[BaseMessage], *args: Any, **kwargs: Any) -> ChatResult:
        self.entradas.append(list(messages))
        return super()._generate(messages, *args, **kwargs)


def llamada(nombre: str, argumentos: dict[str, Any], identificador: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": nombre, "args": argumentos, "id": identificador}])


def modelo_demo() -> ModeloSimulado:
    return ModeloSimulado(
        responses=[
            llamada("buscar_en_apuntes", {"consulta": "definición del F1-Score"}, "b1"),
            AIMessage(content="El F1-Score es la media armónica entre precisión y recall (metricas-de-recuperacion.md)."),
            llamada("calcular_metricas", {"precision": 0.43, "recall": 1.0}, "c1"),
            AIMessage(content="Con precisión 0,43 y recall 1,00, el F1 da 0,6014."),
            AIMessage(
                content=(
                    "El F1-Score es la media armónica entre precisión y recall (metricas-de-recuperacion.md). "
                    "Para precisión 0,43 y recall 1,00 vale 0,6014."
                )
            ),
        ],
        decisiones=[
            DecisionSupervisor(
                siguiente="investigador",
                instruccion="Buscá en los apuntes cómo se define el F1-Score.",
                motivo="Falta la definición.",
            ),
            DecisionSupervisor(
                siguiente="analista",
                instruccion="Calculá el F1 con precisión 0,43 y recall 1,00.",
                motivo="Falta la cuenta.",
            ),
            DecisionSupervisor(siguiente="sintesis", motivo="Están la definición y la cifra."),
        ],
        veredictos=[Veredicto(aprobada=True)],
    )
