from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# Montant MAD non négatif, 2 décimales max, sérialisé en chaîne décimale dans le JSON.
MoneyIn = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=2)]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")
