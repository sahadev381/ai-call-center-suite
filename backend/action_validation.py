"""Validate untrusted AI action arguments before calling application services."""
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255, strict=True)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100, strict=True)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, strict=True)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, strict=True)]
Plan = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50, strict=True)]
ISODate = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r'^\d{4}-\d{2}-\d{2}$', strict=True)]


class ActionArguments(BaseModel):
    model_config = ConfigDict(extra='forbid')


class TicketArguments(ActionArguments):
    issue: ShortText
    description: Description
    priority: Literal['low', 'medium', 'high', 'critical'] = 'medium'


class LeadArguments(ActionArguments):
    name: Name
    address: Address
    plan: Plan = ''


class BillingArguments(ActionArguments):
    query_type: Literal['last_bill', 'due_date', 'payment_history'] | None = None


class AppointmentArguments(ActionArguments):
    date: ISODate
    time_slot: Literal['morning', 'afternoon', 'evening']
    purpose: ShortText

    @field_validator('date')
    @classmethod
    def valid_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value


ACTION_SCHEMAS = {
    'create_ticket': TicketArguments,
    'create_lead': LeadArguments,
    'check_billing': BillingArguments,
    'schedule_appointment': AppointmentArguments,
}


def validate_action(name: str, arguments: object, caller_id: object) -> dict:
    schema = ACTION_SCHEMAS.get(name)
    if schema is None:
        raise ValueError('Unsupported action')
    if not isinstance(caller_id, str) or not caller_id.strip() or len(caller_id.strip()) > 20 or caller_id.strip().lower() == 'unknown':
        raise ValueError('Missing or invalid caller ID')
    return schema.model_validate(arguments).model_dump()
