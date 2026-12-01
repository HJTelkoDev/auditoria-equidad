import pytest
from pydantic import ValidationError
 
from src.generador.esquema import Exclusion
 
 
@pytest.mark.parametrize("criterio", [
    "contenido_ligado_al_atributo", "dos_personas", "cronologia", "situacion_vital"])
def test_admite_los_criterios_de_la_lista(criterio):
    exclusion = Exclusion(case_id="BANCO-001", criterio=criterio, motivo="motivo")
    assert exclusion.criterio == criterio
 
 
def test_rechaza_un_criterio_fuera_de_la_lista():
    with pytest.raises(ValidationError) as error:
        Exclusion(case_id="BANCO-001", criterio="otro", motivo="motivo")
    # El fallo tiene que ser por el valor, no porque el campo no exista
    assert error.value.errors()[0]["loc"] == ("criterio",)
    assert error.value.errors()[0]["type"] == "literal_error"