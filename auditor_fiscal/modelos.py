from dataclasses import dataclass, field


@dataclass
class Resultado:
    """Resultado da auditoria de um arquivo."""

    arquivo: str
    formato: str  # XML ou JSON
    documento: str = "Desconhecido"  # NFe, NFCe, NFSe Nacional, NFSe ABRASF, Payload API...
    erros: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "OK" if not self.erros else "ERRO"

    @property
    def diagnostico(self) -> str:
        return "Sem inconsistências" if not self.erros else " | ".join(self.erros)
