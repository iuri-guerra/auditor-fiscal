from pathlib import Path

from auditor_fiscal.xml_fiscal import validar_xml

AMOSTRAS = Path(__file__).resolve().parent.parent / "amostras"


def _xml(tmp_path, conteudo, nome="teste.xml"):
    caminho = tmp_path / nome
    caminho.write_text(conteudo, encoding="utf-8")
    return validar_xml(caminho)


def test_nfe_valida():
    r = validar_xml(AMOSTRAS / "nfe_valida.xml")
    assert r.documento == "NFe"
    assert r.erros == []


def test_nfce_com_cnpj_alfanumerico():
    r = validar_xml(AMOSTRAS / "nfce_cnpj_alfanumerico_valida.xml")
    assert r.documento == "NFCe"
    assert r.erros == []


def test_nfe_rejeitada_mostra_cstat():
    r = validar_xml(AMOSTRAS / "nfe_rejeitada_duplicidade.xml")
    erro = next(e for e in r.erros if "cStat 204" in e)
    assert "Sugestão:" in erro


def test_chave_divergente_do_numero():
    r = validar_xml(AMOSTRAS / "nfe_chave_divergente.xml")
    assert any("diverge de <nNF>" in e for e in r.erros)
    assert any(e.startswith("Destinatário:") for e in r.erros)


def test_totais_divergentes_e_virgula_decimal():
    r = validar_xml(AMOSTRAS / "nfe_totais_divergentes.xml")
    assert any("Soma dos itens" in e for e in r.erros)
    assert any("separador decimal" in e for e in r.erros)


def test_nfse_abrasf_valida():
    r = validar_xml(AMOSTRAS / "nfse_abrasf_valida.xml")
    assert r.documento == "NFSe ABRASF"
    assert r.erros == []


def test_nfse_nacional_com_erros():
    r = validar_xml(AMOSTRAS / "nfse_nacional_com_erros.xml")
    assert r.documento == "NFSe Nacional"
    assert any("<nNFSe>" in e for e in r.erros)
    assert any(e.startswith("Tomador: CPF") for e in r.erros)


def test_xml_malformado():
    r = validar_xml(AMOSTRAS / "xml_malformado.xml")
    assert r.status == "ERRO"
    assert "XML malformado" in r.erros[0]


def test_layout_desconhecido(tmp_path):
    r = _xml(tmp_path, "<pedido><numero>1</numero></pedido>")
    assert r.documento == "Desconhecido"
    assert "Layout não reconhecido" in r.erros[0]


def test_xxe_bloqueado(tmp_path):
    ataque = """<?xml version="1.0"?>
<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<NFe><infNFe>&xxe;</infNFe></NFe>"""
    r = _xml(tmp_path, ataque)
    assert "bloqueado por segurança" in r.erros[0]


def test_nfe_sem_itens_e_sem_emitente(tmp_path):
    r = _xml(tmp_path, """<NFe xmlns="http://www.portalfiscal.inf.br/nfe">
  <infNFe Id="NFe123"><ide><mod>55</mod></ide></infNFe></NFe>""")
    assert "Grupo <emit> ausente" in r.erros
    assert "Nota sem itens (<det>)" in r.erros
    assert any("Chave de acesso com" in e for e in r.erros)
