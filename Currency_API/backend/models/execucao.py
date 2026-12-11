from datetime import date
from typing import List

from pydantic import BaseModel, validator

from backend.models.moeda import MOEDAS_DISPONIVEIS


class PipelineRequest(BaseModel):
    currencies: List[str]
    start_date: date
    end_date: date
    bulletin: str = "TODOS"

    @validator("start_date")
    def validar_inicio(cls, start_date):
        if start_date < date(2022, 1, 1):
            raise ValueError("A data inicial deve ser igual ou posterior a 01/01/2022.")
        return start_date

    @validator("currencies")
    def validar_moedas(cls, currencies):

        codigos_validos = {moeda["codigo"] for moeda in MOEDAS_DISPONIVEIS}

        if not currencies:
            raise ValueError("Selecione ao menos uma moeda.")
        
        if len(set(currencies)) != len(currencies):
            raise ValueError("Não selecione a mesma moeda mais de uma vez.")
        
        invalidas = sorted(set(currencies) - codigos_validos)

        if invalidas:
            raise ValueError("Moedas não suportadas: " + ", ".join(invalidas))
        
        return currencies

    @validator("end_date")
    def validar_periodo(cls, end_date, values):

        start_date = values.get("start_date")

        if start_date and end_date < start_date:
            raise ValueError("A data final deve ser igual ou posterior à inicial.")
        
        if end_date > date.today():
            raise ValueError("A data final não pode estar no futuro.")
        
        return end_date

    @validator("bulletin")
    def validar_boletim(cls, bulletin):
        
        if bulletin not in {"TODOS", "Abertura", "Fechamento", "Intermediário"}:
            raise ValueError("Tipo de boletim inválido.")
        return bulletin