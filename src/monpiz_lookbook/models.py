"""Content schema of the lookbook.

The YAML files in ``content/`` are validated against these models. They are
strict (unknown keys are rejected) so that a typo in the content fails loudly
instead of silently disappearing from the printed catalogue.
Image paths are kept relative to the assets directory; :mod:`content`
checks that they exist.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Meta(_Model):
    title: Text
    author: Text
    subject: Text = ""


class Identity(_Model):
    logo: Path  # full-colour logo, for light backgrounds
    logo_mask: Path  # single-colour silhouette, tinted for dark backgrounds


class Cover(_Model):
    tagline: Text
    claim: Text
    highlights: list[Text] = Field(default_factory=list, max_length=4)
    photo: Path  # product shot on a white backdrop
    banner: Path | None = None  # full-bleed photo across the top of the cover


class Spec(_Model):
    """A row of a spec table (e.g. Suola — Vibram)."""

    label: Text
    value: Text


class Feature(_Model):
    """A full-bleed "breathing" page: one photo, a title and a line of text."""

    image: Path
    title: Text
    text: str = ""
    label: Text = "Dettaglio"
    focus_x: float = Field(0.5, ge=0.0, le=1.0)
    focus_y: float = Field(0.5, ge=0.0, le=1.0)


class Index(_Model):
    """The contents page, generated from the sections; the photo is optional."""

    title: Text = "Indice"
    photo: Path | None = None


class ImageRef(_Model):
    path: Path
    focus_y: float = Field(0.5, ge=0.0, le=1.0, description="Vertical focal point for cropping")


class Detail(_Model):
    name: Text
    description: Text
    image: Path


class Brand(_Model):
    eyebrow: Text
    title: Text
    folio: Text
    paragraphs: list[Text] = Field(min_length=1, max_length=2)
    banner: ImageRef
    details_title: Text
    details: list[Detail] = Field(min_length=1, max_length=4)


class Variant(_Model):
    """A colourway of a product. Without ``image`` the page shows a placeholder."""

    color: Text
    image: Path | None = None


class Swatch(_Model):
    """A colour of the colour card. Without ``image`` the page shows a placeholder."""

    name: Text
    image: Path | None = None


class Closeup(_Model):
    """A close-up shown beside the master photo (e.g. the toe of a special finish)."""

    label: Text
    image: Path


MAX_COLORS = 14  # two rows of seven swatches


class Product(_Model):
    name: Text
    description: Text
    sizes: Text | None = None
    variants: list[Variant] = Field(min_length=1, max_length=4)
    colors: list[Swatch] = Field(default_factory=list, max_length=MAX_COLORS)
    closeup: Closeup | None = None
    specs: list[Spec] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def _colors_need_a_single_master_photo(self) -> Product:
        # The colour card takes the space of the other photos: the page shows
        # one master photo and every colour as a swatch below it.
        if self.colors and len(self.variants) != 1:
            raise ValueError("con `colors` va indicata una sola variante: la foto master")
        return self

    @model_validator(mode="after")
    def _closeup_needs_a_single_master_photo(self) -> Product:
        # The close-up takes a column of the photo area, beside the one master photo.
        if self.closeup and len(self.variants) != 1:
            raise ValueError("con `closeup` va indicata una sola variante: la foto master")
        return self

    @property
    def master(self) -> Variant:
        return self.variants[0]


class Material(_Model):
    """A material a model is offered in. Without ``image`` the page shows a placeholder."""

    name: Text
    image: Path | None = None


class ShoeModel(_Model):
    """A shoe model (Cortina, Falcade): an introduction page, then its products."""

    name: Text
    description: Text
    image: Path | None = Field(None, description="Hero photo; a placeholder until provided")
    materials: list[Material] = Field(default_factory=list, max_length=4)
    specs: list[Spec] = Field(default_factory=list, max_length=4)
    feature: Feature | None = None  # full-bleed page shown right after the model page
    products: list[Product] = Field(default_factory=list)


class Section(_Model):
    """A part of the lookbook (Donna, Uomo): a divider page, then its models."""

    name: Text
    eyebrow: Text = "Collezione"
    intro: str = ""
    photo: Path | None = None  # full-bleed photo of the divider; a dark page without it
    models: list[ShoeModel] = Field(min_length=1)

    @property
    def products(self) -> list[Product]:
        """Every product of the section, in page order."""
        return [product for model in self.models for product in model.products]


_TOWN = re.compile(r"\b\d{5}\s+(.+?)(?:,?\s+[A-Z]{2})?$")
_PROVINCE = re.compile(r"[A-Z]{2}")


class Store(_Model):
    name: Text
    address: Text  # full postal address, or just the country for stores abroad
    phone: Text | None = None
    shop: Text | None = None  # URL of the store's online shop
    maps: Text | None = None  # Google Maps link, when the one made from name and address is not right
    at: tuple[float, float] | None = None  # (latitude, longitude), to place the store on the map

    @property
    def town(self) -> str:
        """The town of the address: after the postcode ("31029 Vittorio Veneto TV"), else its
        last part that is not a province code ("Castrette, TV" -> "Castrette")."""
        match = _TOWN.search(self.address)
        if match:
            return match.group(1)
        parts = [part.strip() for part in self.address.split(",")]
        while len(parts) > 1 and _PROVINCE.fullmatch(parts[-1]):
            parts.pop()
        return parts[-1]

    @property
    def maps_url(self) -> str:
        if self.maps:
            return self.maps
        query = quote(f"{self.name} {self.address}")
        return f"https://www.google.com/maps/search/?api=1&query={query}"

    @property
    def link(self) -> str:
        """Where the store name points: its online shop when it has one, else the map."""
        return self.shop or self.maps_url


class Region(_Model):
    region: Text
    stores: list[Store] = Field(min_length=1)


class MapLabel(_Model):
    name: Text
    at: tuple[float, float]  # (latitude, longitude)


class RetailersMap(_Model):
    """Area drawn on the retailers page; stores outside it are mentioned below the map."""

    north: float = 47.05
    south: float = 44.75
    west: float = 9.2
    east: float = 14.1
    labels: list[MapLabel] = Field(default_factory=list)


class Retailers(_Model):
    eyebrow: Text
    title: Text
    intro: str = ""
    map: RetailersMap = Field(default_factory=RetailersMap)
    regions: list[Region] = Field(min_length=1)


class Closing(_Model):
    title: Text
    text: Text
    contacts: list[list[Text]] = Field(default_factory=list)
    photo: Path | None = None  # back cover photo; a plain olive page without it


class Web(_Model):
    """Settings of the digital edition (``monpiz-lookbook web``)."""

    url: Text | None = None  # public address, e.g. https://lookbook.monpiz.it
    share_image: Path | None = None  # preview image for Instagram/WhatsApp; the cover banner by default


class Lookbook(_Model):
    meta: Meta
    identity: Identity
    cover: Cover
    brand: Brand
    index: Index | None = None
    sections: list[Section] = Field(min_length=1)
    retailers: Retailers | None = None
    closing: Closing | None = None
    web: Web = Field(default_factory=Web)

    def asset_paths(self) -> Iterator[Path]:
        """Yield every asset referenced by the content (relative paths)."""
        yield self.identity.logo
        yield self.identity.logo_mask
        yield self.cover.photo
        if self.cover.banner is not None:
            yield self.cover.banner
        yield self.brand.banner.path
        yield from (detail.image for detail in self.brand.details)
        if self.index is not None and self.index.photo is not None:
            yield self.index.photo
        if self.closing is not None and self.closing.photo is not None:
            yield self.closing.photo
        if self.web.share_image is not None:
            yield self.web.share_image
        for section in self.sections:
            if section.photo is not None:
                yield section.photo
            for model in section.models:
                if model.image is not None:
                    yield model.image
                if model.feature is not None:
                    yield model.feature.image
                yield from (m.image for m in model.materials if m.image is not None)
                for product in model.products:
                    yield from (v.image for v in product.variants if v.image is not None)
                    yield from (c.image for c in product.colors if c.image is not None)
                    if product.closeup is not None:
                        yield product.closeup.image
