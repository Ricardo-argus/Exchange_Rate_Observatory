from datetime import date
from typing import List
from pydantic import BaseModel, field_validator, FieldValidationInfo
from backend.models.moeda import MOEDAS_DISPONIVEIS
from logging import getLogger

logger = getLogger(__name__)


# Pydantic model for handling pipeline execution requests
class PipelineRequest(BaseModel):
    currencies: List[str]
    start_date: date
    end_date: date
    bulletin: str = "TODOS"

    # Validator for the start date to ensure it is not before 01/01/2022
    @field_validator("start_date")
    def validar_inicio(cls, start_date: date) -> date:
        if start_date < date(2022, 1, 1):
            raise ValueError("A data inicial deve ser igual ou posterior a 01/01/2022.")
        return start_date

    # Validator for the selected currencies to ensure they are valid and unique
    @field_validator("currencies")
    def validar_moedas(cls, currencies: List[str]) -> List[str]:

        codigos_validos = {moeda["codigo"] for moeda in MOEDAS_DISPONIVEIS}

        if not currencies:
            raise ValueError("Selecione ao menos uma moeda.")
        
        if len(set(currencies)) != len(currencies):
            raise ValueError("Não selecione a mesma moeda mais de uma vez.")
        
        invalidas = sorted(set(currencies) - codigos_validos)

        if invalidas:
            raise ValueError("Moedas não suportadas: " + ", ".join(invalidas))
        
        logger.info("Validated currencies: %s", currencies)
        
        return currencies
    
    # Validator for the end date to ensure it is not before the start date and not in the future
    @field_validator("end_date")
    def validar_periodo(cls, end_date: date, info: FieldValidationInfo) -> date:

        start_date = info.data.get("start_date")

        if start_date and end_date < start_date:
            raise ValueError("A data final deve ser igual ou posterior à inicial.")
        
        if end_date > date.today():
            raise ValueError("A data final não pode estar no futuro.")

        return end_date

    # Validator for the bulletin type to ensure it is one of the allowed values
    @field_validator("bulletin")
    def validar_boletim(cls, bulletin: str) -> str:
        
        if bulletin not in {"TODOS", "Abertura", "Fechamento", "Intermediário"}:
            raise ValueError("Tipo de boletim inválido.")
        
        logger.info("Validated bulletin type: %s", bulletin)

        return bulletin