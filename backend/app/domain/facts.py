"""Typed facts people confirm. Units are integers: grams, millimetres, litres and fils."""

from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.domain.enums import Branding, Category, Condition, Material

PositiveInt = Annotated[int, Field(gt=0, le=10_000_000, strict=True)]
Fils = Annotated[int, Field(ge=0, le=1_000_000_000, strict=True)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Facts(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LotFacts(Facts):
    """Unknown values stay null and block the lot. They are never filled in with a guess."""

    title: Text
    category: Category | None = None
    material: Material | None = None
    quantity: PositiveInt | None = None
    unit_mass_g: PositiveInt | None = None
    length_mm: PositiveInt | None = None
    width_mm: PositiveInt | None = None
    height_mm: PositiveInt | None = None
    packed_volume_l: PositiveInt | None = None
    max_packed_length_mm: PositiveInt | None = None
    condition: Condition | None = None
    gate_code: Text = "G1"
    ready_from: AwareDatetime | None = None
    available_until: AwareDatetime | None = None
    asking_price_fils: Fils | None = None
    branding: Branding | None = None
    powered: bool = False
    release_confirmed: bool = False
    nonstructural_attested: bool = False
    nonhazardous_attested: bool = False
    brand_release_confirmed: bool = False

    @model_validator(mode="after")
    def window_in_order(self):
        if self.ready_from and self.available_until and self.available_until <= self.ready_from:
            raise ValueError("available_until must be after ready_from")
        return self


class DemandFacts(Facts):
    title: Text
    category: Category
    materials: Annotated[list[Material], Field(min_length=1)]
    quantity: PositiveInt
    length_mm: PositiveInt
    width_mm: PositiveInt
    height_mm: PositiveInt
    tol_length_mm: Annotated[int, Field(ge=0, strict=True)]
    tol_width_mm: Annotated[int, Field(ge=0, strict=True)]
    tol_height_mm: Annotated[int, Field(ge=0, strict=True)]
    conditions: Annotated[list[Condition], Field(min_length=1)] = [Condition.GOOD]
    location: Text
    receive_from: AwareDatetime
    receive_until: AwareDatetime
    max_landed_cost_fils: Fils
    procurement_reference: Text
    handling_confirmed: bool

    @model_validator(mode="after")
    def sensible(self):
        if self.receive_until <= self.receive_from:
            raise ValueError("receive_until must be after receive_from")
        if Condition.DAMAGED in self.conditions:
            raise ValueError("damaged items cannot be requested")
        if not self.handling_confirmed:
            raise ValueError("confirm that someone can receive and handle the items")
        return self


class SlotFacts(Facts):
    vehicle: Text
    block_start: AwareDatetime
    block_end: AwareDatetime
    gate_code: Text = "G1"
    destinations: Annotated[list[Text], Field(min_length=1)]
    loading_start: AwareDatetime
    loading_minutes: PositiveInt
    unloading_minutes: PositiveInt
    max_weight_g: PositiveInt
    max_volume_l: PositiveInt
    max_length_mm: PositiveInt
    quote_fils: Fils
    quote_expires_at: AwareDatetime

    @model_validator(mode="after")
    def block_in_order(self):
        if not self.block_start <= self.loading_start < self.block_end:
            raise ValueError("loading must start inside the vehicle block")
        return self
