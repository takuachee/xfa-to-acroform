"""Data models for XFA form structures."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class FormField:
    """A single interactive form field extracted from XFA.

    Coordinates are in PDF points (72 pt = 1 inch), origin at bottom-left of
    the page (PDF convention).  The XFA parser is responsible for converting
    from XFA's top-left / y-down coordinate system.
    """

    name: str
    field_type: str  # text | checkbox | radio | combobox | select | button | signature | numeric | date | password
    x: float  # bottom-left x (PDF points)
    y: float  # bottom-left y (PDF points)
    width: float  # field width (PDF points)
    height: float  # field height (PDF points)
    page: int = 0  # 0-indexed page number

    label: str = ""
    default_value: str = ""

    # For combobox / select / radio fields
    options: List[str] = field(default_factory=list)       # display labels
    option_values: List[str] = field(default_factory=list) # export values

    required: bool = False
    readonly: bool = False
    multiline: bool = False
    max_length: Optional[int] = None
    tooltip: str = ""

    # Radio-button grouping
    group_name: Optional[str] = None  # exclGroup name
    radio_value: str = ""             # export value for this option


@dataclass
class PageInfo:
    """Dimensions and fields for a single page."""

    width: float   # page width  (PDF points)
    height: float  # page height (PDF points)
    fields: List[FormField] = field(default_factory=list)


@dataclass
class FormSchema:
    """Complete form structure parsed from XFA."""

    pages: List[PageInfo] = field(default_factory=list)
    title: str = ""
    xfa_type: str = "static"   # 'static' | 'dynamic' | 'unknown'
    source_metadata: dict = field(default_factory=dict)
