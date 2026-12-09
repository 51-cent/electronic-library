from datetime import UTC, datetime
from typing import Annotated, ClassVar, Generic, Self, TypeVar

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    Strict,
    StringConstraints,
    model_validator,
)

from app.db.types import MAX_RESOURCE_ID

PositiveId = Annotated[int, Field(ge=1, le=MAX_RESOURCE_ID)]
Year = Annotated[int, Field(ge=1, le=9999)]
InputYear = Annotated[Year, Strict()]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]

MAX_PAGE = MAX_RESOURCE_ID
PageNumber = Annotated[int, Field(ge=1, le=MAX_PAGE)]
PageSize = Annotated[int, Field(ge=1, le=100)]


def normalize_utc(value: datetime) -> datetime:
    try:
        return value.astimezone(UTC)
    except OverflowError:
        raise ValueError(
            'Дата после преобразования в UTC выходит за допустимый диапазон.'
        ) from None


UtcDatetime = Annotated[AwareDatetime, AfterValidator(normalize_utc)]


class InputSchema(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ReadSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UpdateSchema(InputSchema):
    non_nullable_fields: ClassVar[tuple[str, ...]] = ()

    @model_validator(mode='after')
    def reject_null_for_required_fields(self) -> Self:
        for name in self.non_nullable_fields:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f'Поле {name} не может быть null.')

        return self


Item = TypeVar('Item')


class Page(ReadSchema, Generic[Item]):
    items: list[Item]
    total: int = Field(ge=0)
    page: PageNumber
    page_size: PageSize


class PageInput(InputSchema):
    page: PageNumber = 1
    page_size: PageSize = 20


class ErrorDetail(ReadSchema):
    code: str
    message: str


class ErrorResponse(ReadSchema):
    detail: ErrorDetail
