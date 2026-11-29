from pathlib import Path

from auditor_fiscal.cstat import consultar_cstat
from auditor_fiscal.sugestoes import separar_sugestao
from auditor_fiscal.xml_fiscal import validar_xml

AMOSTRAS = Path(__file__).resolve().parent.parent / "amostras"


def _nfe_reforma(tmp_path, nome_amostra, substituicoes=()):
    conteudo = (AMOSTRAS / nome_amostra).read_text(encoding="utf-8")
    for antes, depois in substituicoes:
        assert antes in conteudo, antes
        conteudo = conteudo.replace(antes, depois, 1)
    caminho = tmp_path / "nota.xml"
    caminho.write_text(conteudo, encoding="utf-8")
    return validar_xml(caminho)


def test_nfe_com_ibscbs_correto():
    r = validar_xml(AMOSTRAS / "nfe_reforma_ibscbs_valida.xml")
    assert r.status == "OK", r.erros + r.avisos


def test_nfe_com_ibscbs_errado():
    r = validar_xml(AMOSTRAS / "nfe_reforma_ibscbs_com_erros.xml")
    texto = " | ".join(r.erros)
    assert "cStat 1069" in texto  # vCBS diferente de base x alíquota
    assert "cStat 1150" in texto  # vIBS diferente de vIBSUF + vIBSMun
    assert "cStat 1085" in texto and "cStat 1091" in texto  # totais
    assert "<cClassTrib> deve ter 6 dígitos" in texto


def test_regime_normal_sem_ibscbs_gera_alerta():
    r = validar_xml(AMOSTRAS / "nfe_reforma_sem_ibscbs.xml")
    assert r.status == "ALERTA"
    assert r.erros == []
    assert "1115" in r.avisos[0]


def test_sem_alerta_antes_da_obrigatoriedade(tmp_path):
    r = _nfe_reforma(tmp_path, "nfe_reforma_sem_ibscbs.xml",
                     [("<dhEmi>2026-11-25", "<dhEmi>2026-07-25")])
    assert r.avisos == []


def test_sem_alerta_para_simples_nacional_em_2026(tmp_path):
    r = _nfe_reforma(tmp_path, "nfe_reforma_sem_ibscbs.xml", [("<CRT>3</CRT>", "<CRT>1</CRT>")])
    assert r.avisos == []


def test_alerta_para_simples_nacional_a_partir_de_2027(tmp_path):
    r = _nfe_reforma(tmp_path, "nfe_reforma_sem_ibscbs.xml",
                     [("<CRT>3</CRT>", "<CRT>1</CRT>"), ("<dhEmi>2026-11-25", "<dhEmi>2027-01-05")])
    assert len(r.avisos) == 1


def test_nfse_simples_nacional_sem_alerta_em_2026(tmp_path):
    r = _nfe_reforma(tmp_path, "nfse_nacional_com_erros.xml", [(
        "          <CNPJ>11222333000181</CNPJ>\n        </prest>",
        "          <CNPJ>11222333000181</CNPJ>\n          <regTrib><opSimpNac>3</opSimpNac></regTrib>\n        </prest>",
    )])
    assert not any("DPS sem grupo" in a for a in r.avisos)


def test_reducao_de_aliquota_usa_aliquota_efetiva(tmp_path):
    # CBS com redução de 60%: alíquota efetiva 0,36% -> 100.00 x 0,36% = 0.36
    r = _nfe_reforma(tmp_path, "nfe_reforma_ibscbs_valida.xml", [
        ("<pCBS>0.9000</pCBS>\n                <vCBS>0.90</vCBS>",
         "<pCBS>0.9000</pCBS>\n                <gRed><pRedAliq>60.0000</pRedAliq><pAliqEfet>0.3600</pAliqEfet></gRed>"
         "\n                <vCBS>0.36</vCBS>"),
        ("<vCBS>1.35</vCBS>", "<vCBS>0.81</vCBS>"),
    ])
    assert r.status == "OK", r.erros


def test_totais_sem_itens_com_ibscbs(tmp_path):
    conteudo = (AMOSTRAS / "nfe_reforma_ibscbs_valida.xml").read_text(encoding="utf-8")
    inicio, fim = conteudo.index("        <imposto>"), conteudo.index("        </imposto>\n") + len("        </imposto>\n")
    conteudo = conteudo[:inicio] + conteudo[fim:]
    inicio, fim = conteudo.index("        <imposto>"), conteudo.index("        </imposto>\n") + len("        </imposto>\n")
    conteudo = conteudo[:inicio] + conteudo[fim:]
    caminho = tmp_path / "nota.xml"
    caminho.write_text(conteudo, encoding="utf-8")
    r = validar_xml(caminho)
    assert any("cStat 1118" in e for e in r.erros)


def test_nfse_nacional_sem_ibscbs_gera_alerta():
    r = validar_xml(AMOSTRAS / "nfse_nacional_com_erros.xml")
    assert any("DPS sem grupo IBSCBS" in a for a in r.avisos)


def test_nfse_nacional_com_ibscbs_invalido(tmp_path):
    r = _nfe_reforma(tmp_path, "nfse_nacional_com_erros.xml", [(
        "        <valores>\n          <vServPrest>",
        "        <IBSCBS><finNFSe>5</finNFSe><indFinal>1</indFinal><cIndOp>123</cIndOp></IBSCBS>\n"
        "        <valores>\n          <vServPrest>",
    )])
    texto = " | ".join(r.erros)
    assert "<finNFSe>" in texto and "<cIndOp>" in texto
    assert not any("DPS sem grupo" in a for a in r.avisos)


def test_cstat_da_reforma_na_tabela():
    assert consultar_cstat("1115").descricao == "Grupo IBSCBS não informado"
    assert "vCBS" in consultar_cstat(1069).descricao


def test_erros_da_reforma_tem_sugestao():
    for amostra in ("nfe_reforma_ibscbs_com_erros.xml", "nfe_reforma_sem_ibscbs.xml"):
        r = validar_xml(AMOSTRAS / amostra)
        for mensagem in r.erros + r.avisos:
            assert separar_sugestao(mensagem)[1], mensagem
