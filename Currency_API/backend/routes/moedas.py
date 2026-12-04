from fastapi import APIRouter

from backend.services.moeda_service import listar_moedas

router = APIRouter(prefix="/api/moedas", tags=["moedas"])


@router.get("")
def obter_moedas():
    return listar_moedas()