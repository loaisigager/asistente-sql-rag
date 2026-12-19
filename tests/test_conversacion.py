from domain.conversation import build_follow_up_context


def turno(n):
    return [
        {"role": "user", "content": f"P{n}"},
        {"role": "assistant", "content": f"R{n}"},
    ]


def par(historial):
    ctx = build_follow_up_context(historial, "actual")
    return ctx and (ctx["previous_question"], ctx["previous_answer"])


def test_sin_turnos_completos_no_hay_contexto():
    assert build_follow_up_context([], "actual") is None
    assert build_follow_up_context([{"role": "user", "content": "P1"}], "actual") is None


def test_segunda_pregunta_recibe_el_primer_turno():
    assert build_follow_up_context(turno(1), "actual") == {
        "previous_question": "P1",
        "previous_answer": "R1",
        "current_question": "actual",
        "is_follow_up": True,
    }


def test_tercera_pregunta_no_cruza_turnos():
    assert par(turno(1) + turno(2)) == ("P2", "R2")


def test_un_turno_fallido_se_salta():
    fallida = [{"role": "user", "content": "P2"}]
    assert par(turno(1) + fallida) == ("P1", "R1")
    assert par(turno(1) + fallida + turno(3)) == ("P3", "R3")


def test_historial_recortado_que_empieza_con_respuesta():
    assert par(turno(1)[1:]) is None
    assert par(turno(1)[1:] + turno(2)) == ("P2", "R2")
