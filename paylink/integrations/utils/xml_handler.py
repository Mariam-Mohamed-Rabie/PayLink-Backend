"""SOAP-style XML helpers (used by AquaCo).

* build_request(): builds the envelope with ElementTree, which escapes every
  value, so a customer input can never inject XML.
* parse_response(): parses safely. DTD / entity declarations are rejected
  before parsing (they enable "billion laughs" style attacks), using only the
  standard library.

Pure Python, no I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from xml.etree import ElementTree as ET
from xml.parsers import expat

SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
ET.register_namespace("soap", SOAP_NS)


class XmlError(Exception):
    """The text is not valid, safe XML, or is not the expected SOAP shape."""


class SoapFaultError(XmlError):
    """The server answered with a SOAP <Fault> instead of a normal reply."""

    def __init__(self, faultcode: str, faultstring: str) -> None:
        super().__init__(f"SOAP fault {faultcode}: {faultstring}")
        self.faultcode = faultcode
        self.faultstring = faultstring


@dataclass(frozen=True, slots=True)
class SoapMessage:
    """The first element inside <Body>: its name and its simple child fields."""

    name: str
    fields: dict[str, str]


def build_request(operation: str, namespace: str, fields: dict[str, str]) -> bytes:
    """Build ``<Envelope><Body><operation xmlns=namespace>fields...``."""
    envelope = ET.Element(f"{{{SOAP_NS}}}Envelope")
    body = ET.SubElement(envelope, f"{{{SOAP_NS}}}Body")
    op = ET.SubElement(body, operation, {"xmlns": namespace})
    for name, value in fields.items():
        ET.SubElement(op, name).text = value
    return ET.tostring(envelope, encoding="utf-8", xml_declaration=True)


def _local(tag: str) -> str:
    """'{namespace}Name' -> 'Name'."""
    return tag.rsplit("}", 1)[-1]


def _reject_dtd(raw: bytes) -> None:
    parser = expat.ParserCreate()

    def _forbidden(*_args: object) -> None:
        raise XmlError("DTD and entity declarations are not allowed")

    parser.StartDoctypeDeclHandler = _forbidden
    try:
        parser.Parse(raw, True)
    except expat.ExpatError as exc:
        raise XmlError(f"malformed XML: {exc}") from exc


def parse_response(raw: bytes) -> SoapMessage:
    """Parse a SOAP-style reply. Raises XmlError / SoapFaultError."""
    _reject_dtd(raw)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:  # pragma: no cover - _reject_dtd already parsed it
        raise XmlError(f"malformed XML: {exc}") from exc

    if _local(root.tag) != "Envelope":
        raise XmlError("root element is not a SOAP Envelope")
    body = next((child for child in root if _local(child.tag) == "Body"), None)
    if body is None or len(body) == 0:
        raise XmlError("SOAP Body is missing or empty")

    first = body[0]
    fields = {_local(child.tag): (child.text or "").strip() for child in first}
    if _local(first.tag) == "Fault":
        raise SoapFaultError(fields.get("faultcode", ""), fields.get("faultstring", ""))
    return SoapMessage(name=_local(first.tag), fields=fields)
