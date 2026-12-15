from fastapi import APIRouter
from backend.services.moeda_service import listar_moedas

# Router for handling requests related to available currencies
router = APIRouter(prefix="/api/moedas", tags=["moedas"])


# Endpoint for retrieving the list of available currencies
@router.get("")
def obter_moedas():
    return listar_moedas()