from dataclasses import dataclass, field


@dataclass
class Resultado:
    """Resultado da auditoria de um arquivo.

    - erros: inconsistências que causam (ou podem causar) rejeição.
    - avisos: pontos de atenção que hoje não rejeitam a nota, mas merecem revisão
      (ex.: grupo IBS/CBS ausente enquanto a rejeição 1115 está adiada).
    """

    arquivo: str
    formato: str  # XML ou JSON
    documento: str = "Desconhecido"  # NFe, NFCe, NFSe Nacional, NFSe ABRASF, Payload API...
    erros: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.erros:
            return "ERRO"
        if self.avisos:
            return "ALERTA"
        return "OK"

    @property
    def diagnostico(self) -> str:
        mensagens = self.erros + [f"[Alerta] {a}" for a in self.avisos]
        return " | ".join(mensagens) if mensagens else "Sem inconsistências"
