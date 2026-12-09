import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from auditor_fiscal.sugestoes import separar_sugestao  # noqa: E402


def _resultados_auditoria(app):
    """Painéis de resultado da aba Auditar (ignora o painel do retorno opcional da aba Comparar)."""
    return [e for e in app.expander if "Retorno da rejeição" not in e.label]


@pytest.fixture
def app():
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.run()
    assert not at.exception
    return at


def test_app_audita_amostras_por_padrao(app):
    metricas = {m.label: m.value for m in app.metric}
    assert metricas["Arquivos auditados"] == "20"
    assert metricas["Com erros"] == "14"
    assert metricas["Com alertas"] == "1"
    # cada erro das amostras deve vir acompanhado de uma sugestão
    assert len(app.info) >= 1
    assert any("Sugestão" in i.value for i in app.info)


def test_filtro_so_ok(app):
    app.radio[0].set_value("OK").run()
    assert len(_resultados_auditoria(app)) == 5


def test_filtro_alerta_mostra_reforma(app):
    app.radio[0].set_value("Com alerta").run()
    assert len(_resultados_auditoria(app)) == 1
    assert any("IBSCBS" in w.value for w in app.warning)


def test_consulta_cstat(app):
    app.text_input[0].set_value("539").run()
    assert any("539" in m.value for m in app.markdown)
    assert any("Consulte a nota original" in i.value for i in app.info)


def test_cstat_desconhecido(app):
    app.text_input[0].set_value("9876").run()
    assert any("ainda não está na tabela" in w.value for w in app.warning)


def test_sugestao_para_erro_de_cstat_e_comum():
    problema, sugestao = separar_sugestao("Nota não autorizada pela SEFAZ: cStat 204 - X >> Sugestão: Faça Y")
    assert problema.endswith("X") and sugestao == "Faça Y"
    assert separar_sugestao("XML malformado: linha 1")[1] is not None
    assert separar_sugestao("mensagem que ninguém conhece") == ("mensagem que ninguém conhece", None)


def test_colar_retorno(app):
    app.text_area[0].set_value(
        "<retEnviNFe><cStat>656</cStat><xMotivo>Rejeição: Consumo Indevido</xMotivo></retEnviNFe>"
    ).run()
    metricas = {m.label: m.value for m in app.metric}
    assert metricas["Arquivos auditados"] == "1"  # ao colar, os exemplos são desligados
    assert any("cStat 656" in e.value for e in app.error)


def test_comparar_com_exemplo(app):
    toggle = next(t for t in app.toggle if "exemplo fictício" in t.label)
    toggle.set_value(True).run()
    botao = next(b for b in app.button if b.label == "Comparar")
    botao.click().run()
    assert not app.exception
    metricas = {m.label: m.value for m in app.metric}
    assert metricas["Podem estar ligadas à rejeição"] == "1"
    assert metricas["Provavelmente relevantes"] == "1"


def test_comparar_sem_arquivos_botao_desabilitado(app):
    botao = next(b for b in app.button if b.label == "Comparar")
    assert botao.disabled
