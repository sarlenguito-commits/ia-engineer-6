import io
import json
import logging
import sys

import main
from config import load_llm_settings
from modelo_simulado import modelo_demo

ENV = {"ANTHROPIC_API_KEY": "clave-falsa", "ANTHROPIC_MODEL": "claude-haiku-5-5"}


def test_la_demostracion_simulada_corre_sin_red_ni_clave(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["main.py", "--simulado"])
    assert main.main() == 0
    salida = capsys.readouterr().out
    assert "[supervisor] decide investigador" in salida and "[analista]" in salida
    assert "Respuesta:" in salida and "Validación: aprobada" in salida


def test_el_diagrama_mermaid_sale_por_consola(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["main.py", "--mermaid"])
    assert main.main() == 0
    salida = capsys.readouterr().out
    assert "supervisor" in salida and "validacion" in salida and "-->" in salida


def test_corrida_con_traza_sin_claves(monkeypatch, tmp_path, capsys, caplog):
    caplog.set_level(logging.INFO, logger="orquestador")
    destino = tmp_path / "traza.json"
    monkeypatch.setattr(sys, "argv", ["main.py", "--traza", str(destino)])
    monkeypatch.setattr(main, "load_llm_settings", lambda: load_llm_settings(ENV))
    monkeypatch.setattr(main, "create_model", lambda settings: modelo_demo())
    assert main.main() == 0
    texto = destino.read_text(encoding="utf-8")
    traza = json.loads(texto)
    assert traza["modelo"] == "claude-haiku-5-5" and traza["origen"] == "corrida real"
    assert [d["siguiente"] for d in traza["decisiones"]] == ["investigador", "analista", "sintesis"]
    assert traza["validada"] and len(traza["pasos"]) == 7
    assert traza["configuracion"] == {"max_pasos": 6, "max_revisiones": 1, "recursion_limit": 40, "recursion_especialista": 12}
    assert "clave-falsa" not in texto + capsys.readouterr().out + caplog.text
    assert "Nodo supervisor:" in caplog.text and "Consulta en" in caplog.text


def test_simulado_con_otra_pregunta_o_con_traza_avisa_en_vez_de_ignorarlas(monkeypatch, tmp_path, caplog):
    for argumentos in (["¿Qué es Pinecone?", "--simulado"], ["--simulado", "--traza", str(tmp_path / "x.json")]):
        monkeypatch.setattr(sys, "argv", ["main.py", *argumentos])
        assert main.main() == 1
    assert "--simulado corre solo la pregunta de la demostración" in caplog.text
    assert not (tmp_path / "x.json").exists()


def test_si_no_se_llega_a_validar_no_muestra_parentesis_vacios(capsys):
    resultado = main.Resultado(
        pregunta="p", respuesta="r", terminado=False, validada=False, observaciones="", pasos=[], decisiones=[], aportes=[], validaciones=[]
    )
    main.mostrar(resultado)
    assert "Validación: no se llegó a validar" in capsys.readouterr().out


def test_con_la_salida_en_cp1252_imprime_simbolos_y_guarda_la_traza(monkeypatch, tmp_path):
    destino = tmp_path / "traza.json"
    crudo = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(crudo, encoding="cp1252"))
    monkeypatch.setattr(sys, "argv", ["main.py", "--traza", str(destino)])
    monkeypatch.setattr(main, "load_llm_settings", lambda: load_llm_settings(ENV))
    monkeypatch.setattr(main, "create_model", lambda settings: modelo_demo())
    monkeypatch.setattr(main, "mostrar", lambda resultado: print("F1 ≈ 0,60"))
    assert main.main() == 0
    sys.stdout.flush()
    assert destino.exists() and "F1 ≈ 0,60" in crudo.getvalue().decode("utf-8")


def test_si_mostrar_falla_la_traza_ya_quedo_guardada(monkeypatch, tmp_path):
    destino = tmp_path / "traza.json"
    monkeypatch.setattr(sys, "argv", ["main.py", "--traza", str(destino)])
    monkeypatch.setattr(main, "load_llm_settings", lambda: load_llm_settings(ENV))
    monkeypatch.setattr(main, "create_model", lambda settings: modelo_demo())

    def fallar(resultado):
        raise UnicodeEncodeError("cp1252", "≈", 0, 1, "sin el símbolo")

    monkeypatch.setattr(main, "mostrar", fallar)
    assert main.main() == 1
    assert json.loads(destino.read_text(encoding="utf-8"))["validada"]


def test_sin_clave_avisa_sin_traceback(monkeypatch, caplog):
    monkeypatch.setattr(sys, "argv", ["main.py", "hola"])
    monkeypatch.setattr("os.environ", {})
    assert main.main() == 1
    assert "Falta ANTHROPIC_API_KEY" in caplog.text


def test_un_error_del_proveedor_se_explica_en_una_linea(monkeypatch, caplog):
    monkeypatch.setattr(sys, "argv", ["main.py", "hola"])
    monkeypatch.setattr(main, "load_llm_settings", lambda: load_llm_settings(ENV))

    def fallar(settings):
        raise ConnectionError("sin conexión")

    monkeypatch.setattr(main, "create_model", fallar)
    assert main.main() == 1
    assert "No se pudo completar: ConnectionError: sin conexión" in caplog.text


def test_pregunta_vacia_se_informa(monkeypatch, caplog):
    monkeypatch.setattr(sys, "argv", ["main.py", "   "])
    monkeypatch.setattr(main, "load_llm_settings", lambda: load_llm_settings(ENV))
    monkeypatch.setattr(main, "create_model", lambda settings: modelo_demo())
    assert main.main() == 1
    assert "La pregunta está vacía" in caplog.text
