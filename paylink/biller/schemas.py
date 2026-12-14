"""Pydantic v2 schemas for the Biller Catalog API."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


FieldTypeLiteral = Literal["text", "number", "phone", "date"]


class CategoryOut(BaseModel):
    id: int
    code: str
    name: str


class FieldIn(BaseModel):
    name: str
    label: str
    field_type: FieldTypeLiteral
    is_required: bool = True
    display_order: int = 0


class FieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    name: str
    label: str
    field_type: FieldTypeLiteral
    is_required: bool
    display_order: int


class ServiceIn(BaseModel):
    code: str
    name: str
    min_amount: Decimal
    max_amount: Decimal
    fields: list[FieldIn] = Field(default_factory=list)


class ServiceUpdateIn(BaseModel):
    name: str | None = None
    min_amount: Decimal | None = None
    max_amount: Decimal | None = None


class ServiceOut(BaseModel):
    id: int
    biller_id: int
    code: str
    name: str
    min_amount: Decimal
    max_amount: Decimal
    is_active: bool
    fields: list[FieldOut]


class CustomerServiceOut(BaseModel):
    id: int
    code: str
    name: str
    effective_min_amount: Decimal
    effective_max_amount: Decimal
    required_fields: list[FieldOut]


class BillerIn(BaseModel):
    category_id: int
    code: str
    name: str


class BillerUpdateIn(BaseModel):
    category_id: int | None = None
    name: str | None = None


class BillerOut(BaseModel):
    id: int
    category_id: int
    code: str
    name: str
    is_active: bool
    services: list[ServiceOut]


class CustomerBillerOut(BaseModel):
    id: int
    code: str
    name: str
    category_id: int
    services: list[CustomerServiceOut]
