"""App web do Auditor Fiscal.

Rode no seu computador com:
    streamlit run app.py
"""

import hashlib
import io
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import pandas as pd
import streamlit as st

from auditor_fiscal import __version__
from auditor_fiscal.comparador import (
    IRRELEVANTE,
    NEUTRA,
    RELEVANTE,
    ROTULOS_CLASSIFICACAO,
    comparar,
    para_csv,
    para_json,
    para_markdown,
)
from auditor_fiscal.cstat import TABELA_CSTAT, consultar_cstat
from auditor_fiscal.entrada import ErroEntrada
from auditor_fiscal.modelos import Resultado
from auditor_fiscal.relatorio import VALIDADORES, gerar_csv_bytes
from auditor_fiscal.sugestoes import separar_sugestao

PASTA_AMOSTRAS = Path(__file__).parent / "amostras"
PASTA_EXEMPLO_COMPARADOR = PASTA_AMOSTRAS / "comparador"
LIMITE_ARQUIVOS = 500
LIMITE_BYTES_ARQUIVO = 5 * 1024 * 1024  # 5 MB por XML/JSON

st.set_page_config(page_title="Auditor Fiscal", layout="wide")


# ---------------------------------------------------------------------------
# Processamento
# ---------------------------------------------------------------------------

def auditar_conteudo(nome: str, conteudo: bytes) -> Resultado:
    """Grava o arquivo numa pasta temporária, audita e apaga em seguida."""
    validador = VALIDADORES[PurePosixPath(nome).suffix.lower()]
    with tempfile.TemporaryDirectory() as pasta_tmp:
        caminho = Path(pasta_tmp) / PurePosixPath(nome).name
        caminho.write_bytes(conteudo)
        resultado = validador(caminho)
    resultado.arquivo = nome
    return resultado


def extrair_zip(nome_zip: str, conteudo: bytes, avisos: list[str]) -> list[tuple[str, bytes]]:
    arquivos = []
    try:
        with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
            for membro in z.infolist():
                caminho = PurePosixPath(membro.filename.replace("\\", "/"))
                if membro.is_dir() or caminho.suffix.lower() not in VALIDADORES:
                    continue
                if membro.file_size > LIMITE_BYTES_ARQUIVO:
                    avisos.append(f"{nome_zip}/{caminho}: ignorado (maior que 5 MB)")
                    continue
                arquivos.append((f"{nome_zip}/{caminho.name}", z.read(membro)))
    except zipfile.BadZipFile:
        avisos.append(f"{nome_zip}: não é um arquivo .zip válido")
    return arquivos


def coletar_arquivos(uploads, colado: str, usar_amostras: bool, avisos: list[str]) -> list[tuple[str, bytes]]:
    arquivos: list[tuple[str, bytes]] = []
    if colado.strip():
        extensao = "json" if colado.lstrip().startswith(("{", "[")) else "xml"
        arquivos.append((f"conteudo_colado.{extensao}", colado.strip().encode("utf-8")))
    if usar_amostras:
        for caminho in sorted(PASTA_AMOSTRAS.iterdir()):
            if caminho.suffix.lower() in VALIDADORES:
                arquivos.append((caminho.name, caminho.read_bytes()))
    for up in uploads or []:
        conteudo = up.getvalue()
        if up.name.lower().endswith(".zip"):
            arquivos.extend(extrair_zip(up.name, conteudo, avisos))
        elif len(conteudo) > LIMITE_BYTES_ARQUIVO:
            avisos.append(f"{up.name}: ignorado (maior que 5 MB)")
        else:
            arquivos.append((up.name, conteudo))
    if len(arquivos) > LIMITE_ARQUIVOS:
        avisos.append(f"Foram enviados {len(arquivos)} arquivos; só os {LIMITE_ARQUIVOS} primeiros foram auditados.")
        arquivos = arquivos[:LIMITE_ARQUIVOS]
    return arquivos


# ---------------------------------------------------------------------------
# Telas
# ---------------------------------------------------------------------------

BADGE_STATUS = {"OK": ":green-badge[OK]", "ALERTA": ":orange-badge[ALERTA]", "ERRO": ":red-badge[ERRO]"}


def _contagem(r: Resultado) -> str:
    partes = []
    if r.erros:
        partes.append(f"{len(r.erros)} erro(s)")
    if r.avisos:
        partes.append(f"{len(r.avisos)} alerta(s)")
    return f" · {', '.join(partes)}" if partes else ""


def mostrar_resultado(r: Resultado, expandido: bool) -> None:
    rotulo = f"{BADGE_STATUS[r.status]} **{r.arquivo}** · {r.documento}{_contagem(r)}"
    with st.expander(rotulo, expanded=expandido):
        if r.status == "OK":
            st.success("Sem inconsistências.")
            return
        for mensagem, caixa in [(e, st.error) for e in r.erros] + [(a, st.warning) for a in r.avisos]:
            problema, sugestao = separar_sugestao(mensagem)
            caixa(problema)
            if sugestao:
                st.info(f"**Sugestão:** {sugestao}")


def aba_auditoria() -> None:
    st.write("Arraste os arquivos para auditar: notas (NF-e, NFC-e, NFS-e), **retornos** da SEFAZ, "
             "de prefeituras ABRASF ou da NFS-e Nacional, payloads JSON ou um **.zip** com o lote.")

    uploads = st.file_uploader("Arquivos", type=["xml", "json", "zip"], accept_multiple_files=True,
                               label_visibility="collapsed")
    colado = st.text_area("Ou cole aqui o conteúdo de um XML ou JSON (por exemplo, o retorno que o cliente mandou)",
                          height=120, placeholder="<retEnviNFe ...> ou { \"erros\": [...] }")
    usar_amostras = st.toggle("Usar os arquivos de exemplo (fictícios)", value=not uploads and not colado.strip())

    avisos: list[str] = []
    arquivos = coletar_arquivos(uploads, colado, usar_amostras, avisos)
    for aviso in avisos:
        st.warning(aviso)
    if not arquivos:
        st.info("Envie arquivos ou ative os exemplos para ver a auditoria.")
        return

    resultados = [auditar_conteudo(nome, conteudo) for nome, conteudo in arquivos]
    por_status = {s: [r for r in resultados if r.status == s] for s in ("OK", "ALERTA", "ERRO")}

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Arquivos auditados", len(resultados))
    c2.metric("Sem inconsistências", len(por_status["OK"]))
    c3.metric("Com alertas", len(por_status["ALERTA"]))
    c4.metric("Com erros", len(por_status["ERRO"]))

    col_filtro, col_download = st.columns([3, 1])
    filtro = col_filtro.radio("Mostrar", ["Todos", "Com erro", "Com alerta", "OK"], horizontal=True)
    col_download.download_button("Baixar relatório CSV", data=gerar_csv_bytes(resultados),
                                 file_name="relatorio_auditoria.csv", mime="text/csv",
                                 width="stretch")

    visiveis = {"Todos": resultados, "Com erro": por_status["ERRO"],
                "Com alerta": por_status["ALERTA"], "OK": por_status["OK"]}[filtro]
    expandir = len(visiveis) <= 5 or filtro in ("Com erro", "Com alerta")
    for r in visiveis:
        mostrar_resultado(r, expandido=expandir and r.status != "OK")


def aba_cstat() -> None:
    st.write("Recebeu um código de status da SEFAZ? Digite abaixo para ver o motivo e como resolver.")
    codigo = st.text_input("Código cStat", placeholder="Ex.: 539", max_chars=4)

    if codigo:
        info = consultar_cstat(codigo)
        if info is None:
            st.warning(f"O cStat {codigo} ainda não está na tabela. Veja abaixo os códigos conhecidos.")
        else:
            cor = {"Sucesso": "green", "Processamento": "blue", "Rejeição": "red", "Denegação": "orange"}[info.tipo]
            st.markdown(f"### cStat {info.codigo} :{cor}-badge[{info.tipo}]")
            st.markdown(f"**Motivo:** {info.descricao}")
            st.info(f"**Sugestão:** {info.sugestao}")

    st.divider()
    st.caption("Tabela completa (resumo do MOC; o texto oficial pode variar entre versões do manual e UFs)")
    tabela = pd.DataFrame(
        [{"cStat": i.codigo, "Tipo": i.tipo, "Motivo": i.descricao, "Sugestão": i.sugestao}
         for i in TABELA_CSTAT.values()]
    )
    st.dataframe(tabela, hide_index=True, width="stretch")


# ---------------------------------------------------------------------------
# Comparar XMLs
# ---------------------------------------------------------------------------

def _entrada_comparador(rotulo: str, chave: str, ajuda: str) -> bytes | str | None:
    st.markdown(f"**{rotulo}**")
    arquivo = st.file_uploader(rotulo, type=["xml", "json"], key=f"arquivo_{chave}",
                               label_visibility="collapsed", help=ajuda)
    colado = st.text_area(f"Ou cole o conteúdo ({rotulo.lower()})", key=f"texto_{chave}", height=110,
                          label_visibility="collapsed", placeholder="Ou cole aqui o XML ou JSON")
    if arquivo is not None:
        return arquivo.getvalue()
    return colado if colado.strip() else None


def _assinatura(*conteudos) -> str:
    """Identifica a combinação de entradas na sessão, sem guardar o conteúdo."""
    resumo = hashlib.sha256()
    for conteudo in conteudos:
        dado = b"" if conteudo is None else (conteudo.encode("utf-8") if isinstance(conteudo, str) else conteudo)
        resumo.update(hashlib.sha256(dado).digest())
    return resumo.hexdigest()


def aba_comparar() -> None:
    st.write("Descubra o que mudou entre o XML que funcionava e o que foi rejeitado. Cada diferença vem "
             "classificada pelo provável impacto fiscal, com o motivo.")
    st.caption("Aceita NF-e, NFC-e, NFS-e Nacional e NFS-e ABRASF, inclusive dentro de SOAP, JSON ou base64. "
               "Limite: 10 MB por arquivo e 5 MB de texto colado.")

    usar_exemplo = st.toggle("Usar o exemplo fictício (NF-e rejeitada por NCM inexistente)")
    if usar_exemplo:
        antes = (PASTA_EXEMPLO_COMPARADOR / "nfe_antes_autorizada.xml").read_bytes()
        depois = (PASTA_EXEMPLO_COMPARADOR / "nfe_depois_rejeitada.xml").read_bytes()
        retorno = (PASTA_EXEMPLO_COMPARADOR / "retorno_rejeicao_ncm.xml").read_bytes()
        st.caption("Exemplo carregado: NF-e autorizada, a mesma NF-e reemitida e o retorno da rejeição.")
    else:
        col_antes, col_depois = st.columns(2)
        with col_antes:
            antes = _entrada_comparador("XML que funcionava (antes)", "antes",
                                        "O XML autorizado, ou a versão anterior do documento.")
        with col_depois:
            depois = _entrada_comparador("XML com problema (depois)", "depois",
                                         "O XML que foi rejeitado, ou a versão nova do documento.")
        with st.expander("Retorno da rejeição (opcional)"):
            retorno = _entrada_comparador("Retorno da rejeição", "retorno",
                                          "Se informar, as diferenças que podem estar ligadas ao erro vão para o topo.")

    pronto = antes is not None and depois is not None
    if not pronto:
        st.caption("Envie ou cole os dois XMLs para comparar.")
    if st.button("Comparar", type="primary", disabled=not pronto):
        st.session_state["comparacao_pedida"] = _assinatura(antes, depois, retorno)
    if not pronto or st.session_state.get("comparacao_pedida") != _assinatura(antes, depois, retorno):
        return

    try:
        resultado = comparar(antes, depois, retorno)
    except ErroEntrada as e:
        st.error(str(e))
        return

    for aviso in resultado.avisos:
        st.warning(aviso)
    contagens = resultado.contagens()
    if not resultado.diferencas:
        st.success(resultado.resumo())
        return
    st.info(f"{resultado.nome_layout} · {resultado.resumo()}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Provavelmente relevantes", contagens[RELEVANTE])
    c2.metric("Neutras", contagens[NEUTRA])
    c3.metric("Provavelmente irrelevantes", contagens[IRRELEVANTE])
    c4.metric("Podem estar ligadas à rejeição", contagens["relacionadas_rejeicao"])

    col_filtro, col_relacao = st.columns([3, 2])
    rotulos = [ROTULOS_CLASSIFICACAO[c] for c in (RELEVANTE, NEUTRA, IRRELEVANTE)]
    escolhidas = col_filtro.multiselect("Mostrar", rotulos, default=rotulos)
    so_relacionadas = col_relacao.checkbox("Só as que podem estar ligadas à rejeição",
                                           disabled=not contagens["relacionadas_rejeicao"])

    visiveis = [d for d in resultado.diferencas if d.rotulo_classificacao in escolhidas
                and (d.relacionada_rejeicao or not so_relacionadas)]
    tabela = pd.DataFrame([{
        "Relação com a rejeição": "Pode estar ligada" if d.relacionada_rejeicao else "",
        "Classificação": d.rotulo_classificacao,
        "Campo": d.campo,
        "Antes": d.antes,
        "Depois": d.depois,
        "Motivo": d.motivo + (f" · {d.motivo_relacao}" if d.relacionada_rejeicao else ""),
        "Caminho": d.caminho,
    } for d in visiveis])
    if tabela.empty:
        st.caption("Nenhuma diferença com os filtros escolhidos.")
    else:
        st.dataframe(tabela, hide_index=True, width="stretch")
    if contagens["relacionadas_rejeicao"]:
        st.caption("A ligação com a rejeição é uma estimativa a partir do código e da mensagem do retorno, "
                   "não uma certeza.")

    for d in visiveis:
        if d.detalhes:
            acao = "removido" if d.tipo == "grupo_removido" else "adicionado"
            with st.expander(f"Ver campos do {d.campo} {acao} ({len(d.detalhes)} campos)"):
                st.dataframe(pd.DataFrame(d.detalhes, columns=["Caminho", "Valor"]), hide_index=True,
                             width="stretch")

    st.markdown("**Baixar relatório**")
    d1, d2, d3 = st.columns(3)
    d1.download_button("CSV", para_csv(resultado), "comparacao_xml.csv", "text/csv", width="stretch")
    d2.download_button("JSON", para_json(resultado), "comparacao_xml.json", "application/json", width="stretch")
    d3.download_button("Markdown", para_markdown(resultado), "comparacao_xml.md", "text/markdown",
                       width="stretch")
    st.caption("O relatório contém dados dos XMLs comparados. Para compartilhar num chamado ou post, "
               "anonimize antes (o anonimizador está em desenvolvimento).")


def aba_sobre() -> None:
    st.markdown(f"""
**Auditor Fiscal v{__version__}** · ferramenta de triagem de XMLs fiscais e payloads JSON.

**O que é validado:** estrutura do XML, tags obrigatórias, CNPJ/CPF (incluindo CNPJ alfanumérico),
chave de acesso (DV e cruzamento com as tags da nota), totais × soma dos itens, valores com vírgula,
cStat do protocolo e campos de payloads JSON.

**Retornos de autorização:** lê o retorno da SEFAZ (cStat de cada nota do lote), de prefeituras no
padrão ABRASF (código, mensagem e a correção indicada pelo provedor) e da API da NFS-e Nacional (erros e
alertas). Funciona mesmo quando o retorno vem embrulhado por outro sistema: dentro de um envelope SOAP,
de um JSON ou em base64 compactado.

**Reforma Tributária (IBS/CBS):** na NF-e/NFC-e, confere CST e cClassTrib, o cálculo de IBS estadual,
IBS municipal e CBS por item (inclusive com alíquota reduzida), vIBS = vIBSUF + vIBSMun e os totais
do grupo IBSCBSTot, conforme a NT 2025.002-RTC v1.53. Também avisa quando o grupo IBS/CBS não foi
informado onde já é obrigatório (regime normal desde 03/08/2026 na NF-e; NFS-e Nacional desde
01/10/2026). Hoje a ausência não rejeita a nota, então aparece como **alerta**, não como erro.

**Privacidade:** os arquivos são processados em memória, gravados só numa pasta temporária durante a
análise e apagados em seguida. Nada é armazenado.

Esta ferramenta faz uma **triagem** e não substitui a validação contra os schemas XSD oficiais
nem o retorno da SEFAZ ou da prefeitura.

Código-fonte: [github.com/iuri-guerra/auditor-fiscal](https://github.com/iuri-guerra/auditor-fiscal)
""")


# ---------------------------------------------------------------------------
# Página
# ---------------------------------------------------------------------------

st.title("Auditor Fiscal")
st.caption("Encontre erros em NF-e, NFC-e, NFS-e, retornos da SEFAZ e de prefeituras e payloads JSON, "
           "com sugestão de correção. "
           "Inclui validações de IBS/CBS da Reforma Tributária.")
st.warning("**Na versão online, use apenas arquivos de teste.** Para documentos reais, rode o Auditor no seu "
           "computador (`streamlit run app.py`).")

aba1, aba_comp, aba2, aba3 = st.tabs(["Auditar arquivos", "Comparar XMLs", "Consultar cStat", "Sobre"])
with aba1:
    aba_auditoria()
with aba_comp:
    aba_comparar()
with aba2:
    aba_cstat()
with aba3:
    aba_sobre()
