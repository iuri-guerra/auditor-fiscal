"""Validações da Reforma Tributária do Consumo (IBS e CBS - LC 214/2025).

Referências:
- NF-e/NFC-e: NT 2025.002-RTC v1.53 (out/2026), grupos UB (IBSCBS no item) e W03 (IBSCBSTot).
- NFS-e Nacional: NT SE/CGNFS-e 004/007 (leiaute em produção), grupo IBSCBS da DPS.

Situação considerada (nov/2026):
- NF-e/NFC-e: preenchimento obrigatório para o regime normal (CRT 3) para fatos geradores a partir
  de 03/08/2026 (Ato Conjunto RFB/CGIBS nº 4/2026). A rejeição por ausência do grupo (1115) está
  adiada, então a ausência gera ALERTA. Quando o grupo é preenchido, a SEFAZ valida os cálculos,
  então inconsistências geram ERRO.
- NFS-e Nacional: obrigatório a partir de 01/10/2026 ou 01/12/2026, conforme a operação, mas o ADN
  ainda aceita DPS sem o grupo. A ausência gera ALERTA.
- Simples Nacional (CRT 1/2/4 na NF-e; opSimpNac 2/3 na DPS): IBS/CBS só a partir de 01/01/2027
  (Resolução CGSN nº 191/2026), então não há alerta antes dessa data.

As datas e regras mudam a cada nova versão das notas técnicas: revise este módulo quando sair uma NT nova.
"""

import re
import xml.etree.ElementTree as ET
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

INICIO_OBRIGATORIEDADE_NFE = date(2026, 8, 3)
INICIO_OBRIGATORIEDADE_NFSE = date(2026, 10, 1)
INICIO_OBRIGATORIEDADE_SIMPLES = date(2027, 1, 1)
TOLERANCIA = Decimal("0.01")
CENTAVO = Decimal("0.01")


# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------

def _texto(no: ET.Element | None, caminho: str) -> str | None:
    if no is None:
        return None
    el = no.find(caminho)
    if el is None or el.text is None or not el.text.strip():
        return None
    return el.text.strip()


def _dec(no: ET.Element | None, caminho: str) -> Decimal | None:
    texto = _texto(no, caminho)
    if texto is None:
        return None
    try:
        valor = Decimal(texto)
        return valor if valor.is_finite() else None
    except InvalidOperation:
        return None


def _data_emissao(dh_emi: str | None) -> date | None:
    if not dh_emi:
        return None
    try:
        return date.fromisoformat(dh_emi[:10])
    except ValueError:
        return None


def _calcular_tributo(grupo: ET.Element, campo_aliquota: str, base: Decimal) -> Decimal | None:
    """Valor esperado = base x alíquota (efetiva, se houver redução) - diferimento - devolução."""
    aliquota = _dec(grupo, "gRed/pAliqEfet")
    if aliquota is None:
        aliquota = _dec(grupo, campo_aliquota)
    if aliquota is None:
        return None
    valor = (base * aliquota / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
    valor -= _dec(grupo, "gDif/vDif") or Decimal("0")
    valor -= _dec(grupo, "gDevTrib/vDevTrib") or Decimal("0")
    return valor


def _diferente(a: Decimal | None, b: Decimal | None) -> bool:
    return a is not None and b is not None and abs(a - b) > TOLERANCIA


# ---------------------------------------------------------------------------
# NF-e / NFC-e
# ---------------------------------------------------------------------------

def validar_ibscbs_nfe(inf: ET.Element, erros: list[str], avisos: list[str]) -> None:
    itens = inf.findall("det")
    com_grupo = [(det.get("nItem", str(i)), det.find("imposto/IBSCBS")) for i, det in enumerate(itens, start=1)]
    com_grupo = [(n, g) for n, g in com_grupo if g is not None]
    sem_grupo = [det.get("nItem", str(i)) for i, det in enumerate(itens, start=1)
                 if det.find("imposto/IBSCBS") is None]

    _checar_obrigatoriedade_nfe(inf, sem_grupo, avisos)

    somas = {campo: Decimal("0") for campo in ("vBC", "vIBSUF", "vIBSMun", "vIBS", "vCBS")}
    for n_item, grupo in com_grupo:
        _validar_item(n_item, grupo, erros, somas)

    _validar_totais(inf, bool(com_grupo), somas, erros)


def _checar_obrigatoriedade_nfe(inf: ET.Element, sem_grupo: list[str], avisos: list[str]) -> None:
    if not sem_grupo:
        return
    crt = _texto(inf, "emit/CRT")
    fin_nfe = _texto(inf, "ide/finNFe")
    emissao = _data_emissao(_texto(inf, "ide/dhEmi"))
    if fin_nfe == "4" or emissao is None:
        return
    inicio = INICIO_OBRIGATORIEDADE_NFE if crt == "3" else INICIO_OBRIGATORIEDADE_SIMPLES
    if crt is None or emissao < inicio:
        return
    itens = ", ".join(sem_grupo[:10]) + ("..." if len(sem_grupo) > 10 else "")
    avisos.append(
        f"Reforma Tributária: item(ns) {itens} sem grupo IBSCBS. Para o regime normal (CRT 3) o preenchimento "
        "é obrigatório desde 03/08/2026; a SEFAZ ainda autoriza porque a rejeição 1115 está adiada"
    )


def _validar_item(n_item: str, grupo: ET.Element, erros: list[str], somas: dict[str, Decimal]) -> None:
    prefixo = f"IBS/CBS item {n_item}"

    cst = _texto(grupo, "CST")
    if cst is None or not re.fullmatch(r"\d{3}", cst):
        erros.append(f"{prefixo}: <CST> deve ter 3 dígitos (veio {cst!r})")
    c_class = _texto(grupo, "cClassTrib")
    if c_class is None or not re.fullmatch(r"\d{6}", c_class):
        erros.append(f"{prefixo}: <cClassTrib> deve ter 6 dígitos (veio {c_class!r})")

    g = grupo.find("gIBSCBS")
    if g is None:
        return  # alguns CST não exigem o grupo de valores (ex.: isenção/imunidade)

    v_bc = _dec(g, "vBC")
    g_uf, g_mun, g_cbs = g.find("gIBSUF"), g.find("gIBSMun"), g.find("gCBS")
    for nome, el in (("vBC", v_bc), ("gIBSUF", g_uf), ("gIBSMun", g_mun), ("gCBS", g_cbs)):
        if el is None:
            erros.append(f"{prefixo}: <{nome}> ausente ou inválido em <gIBSCBS>")
    if v_bc is None or g_uf is None or g_mun is None or g_cbs is None:
        return

    v_ibs_uf, v_ibs_mun = _dec(g_uf, "vIBSUF"), _dec(g_mun, "vIBSMun")
    v_ibs, v_cbs = _dec(g, "vIBS"), _dec(g_cbs, "vCBS")

    checagens = (
        ("vIBSUF", v_ibs_uf, _calcular_tributo(g_uf, "pIBSUF", v_bc), "1041"),
        ("vIBSMun", v_ibs_mun, _calcular_tributo(g_mun, "pIBSMun", v_bc), "1052"),
        ("vCBS", v_cbs, _calcular_tributo(g_cbs, "pCBS", v_bc), "1069"),
    )
    for campo, informado, esperado, rejeicao in checagens:
        if informado is None:
            erros.append(f"{prefixo}: <{campo}> ausente ou inválido")
        elif _diferente(informado, esperado):
            erros.append(f"{prefixo}: <{campo}> = {informado}, mas base x alíquota dá {esperado} "
                         f"(SEFAZ rejeita com cStat {rejeicao})")

    # vIBS = vIBSUF + vIBSMun (a NT desconta o crédito presumido quando indDeduzCredPres=1)
    deduz_cred_pres = any(el.text == "1" for el in grupo.iter("indDeduzCredPres"))
    if v_ibs is None:
        erros.append(f"{prefixo}: <vIBS> ausente ou inválido")
    elif not deduz_cred_pres and v_ibs_uf is not None and v_ibs_mun is not None \
            and _diferente(v_ibs, v_ibs_uf + v_ibs_mun):
        erros.append(f"{prefixo}: <vIBS> = {v_ibs}, mas vIBSUF + vIBSMun = {v_ibs_uf + v_ibs_mun} "
                     "(SEFAZ rejeita com cStat 1150)")

    for campo, valor in (("vBC", v_bc), ("vIBSUF", v_ibs_uf), ("vIBSMun", v_ibs_mun),
                         ("vIBS", v_ibs), ("vCBS", v_cbs)):
        if valor is not None:
            somas[campo] += valor


def _validar_totais(inf: ET.Element, tem_itens_com_grupo: bool, somas: dict[str, Decimal],
                    erros: list[str]) -> None:
    tot = inf.find("total/IBSCBSTot")
    if tot is None:
        if tem_itens_com_grupo:
            erros.append("Totais: grupo <IBSCBSTot> ausente, mas há itens com IBS/CBS (SEFAZ rejeita com cStat 1119)")
        return
    if not tem_itens_com_grupo:
        erros.append("Totais: grupo <IBSCBSTot> informado sem nenhum item com IBS/CBS (SEFAZ rejeita com cStat 1118)")
        return

    checagens = (
        ("vBCIBSCBS", "vBCIBSCBS", somas["vBC"], "1076"),
        ("vIBSUF", "gIBS/gIBSUF/vIBSUF", somas["vIBSUF"], "1080"),
        ("vIBSMun", "gIBS/gIBSMun/vIBSMun", somas["vIBSMun"], "1084"),
        ("vIBS", "gIBS/vIBS", somas["vIBS"], "1085"),
        ("vCBS", "gCBS/vCBS", somas["vCBS"], "1091"),
    )
    for nome, caminho, soma, rejeicao in checagens:
        informado = _dec(tot, caminho)
        if informado is not None and informado != soma:
            erros.append(f"Totais: <{nome}> = {informado}, mas a soma dos itens é {soma} "
                         f"(SEFAZ rejeita com cStat {rejeicao})")


# ---------------------------------------------------------------------------
# NFS-e Padrão Nacional
# ---------------------------------------------------------------------------

def validar_ibscbs_nfse(inf_dps: ET.Element, erros: list[str], avisos: list[str]) -> None:
    grupo = inf_dps.find("IBSCBS")
    if grupo is None:
        emissao = _data_emissao(_texto(inf_dps, "dhEmi"))
        # opSimpNac: 1 = não optante, 2 = MEI, 3 = ME/EPP do Simples Nacional
        simples = _texto(inf_dps, "prest/regTrib/opSimpNac") in {"2", "3"}
        inicio = INICIO_OBRIGATORIEDADE_SIMPLES if simples else INICIO_OBRIGATORIEDADE_NFSE
        if emissao is not None and emissao >= inicio:
            avisos.append(
                "Reforma Tributária: DPS sem grupo IBSCBS. Obrigatório desde 01/10/2026 ou 01/12/2026, conforme "
                "a operação (Simples Nacional a partir de 01/01/2027); o ADN ainda aceita a nota sem o grupo"
            )
        return

    fin = _texto(grupo, "finNFSe")
    if fin not in {"0", "1", "2"}:
        erros.append(f"IBS/CBS da DPS: <finNFSe> deve ser 0 (regular), 1 (crédito) ou 2 (débito), veio {fin!r}")
    ind_final = _texto(grupo, "indFinal")
    if ind_final not in {"0", "1"}:
        erros.append(f"IBS/CBS da DPS: <indFinal> deve ser 0 ou 1, veio {ind_final!r}")
    c_ind_op = _texto(grupo, "cIndOp")
    if c_ind_op is None or not re.fullmatch(r"\d{6}", c_ind_op):
        erros.append(f"IBS/CBS da DPS: <cIndOp> deve ter 6 dígitos (veio {c_ind_op!r})")
