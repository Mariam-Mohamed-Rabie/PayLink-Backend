"""Unit tests for utils/xml_handler.py (SOAP-style XML, safe parsing)."""

from __future__ import annotations

import pytest

from paylink.integrations.utils.xml_handler import (
    SoapFaultError,
    SoapMessage,
    XmlError,
    build_request,
    parse_response,
)

NS = "urn:aquaco:billing"

REPLY = (
    '<?xml version="1.0"?>'
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>'
    '<BillInquiryResponse xmlns="urn:aquaco:billing">'
    "<ResultCode>0</ResultCode><AmountDue> 120.50 </AmountDue>"
    "</BillInquiryResponse></soap:Body></soap:Envelope>"
).encode()


class TestBuildRequest:
    def test_round_trips_through_the_parser(self) -> None:
        raw = build_request("PayBill", NS, {"AccountNo": "778899", "Amount": "50.00"})
        message = parse_response(raw)
        assert message == SoapMessage(name="PayBill", fields={"AccountNo": "778899", "Amount": "50.00"})

    def test_values_are_escaped_so_input_cannot_inject_xml(self) -> None:
        nasty = "<x>&</x><AccountNo>evil</AccountNo>"
        raw = build_request("BillInquiry", NS, {"AccountNo": nasty})
        assert b"<x>" not in raw
        assert parse_response(raw).fields == {"AccountNo": nasty}  # came back as plain text

    def test_declares_the_operation_namespace(self) -> None:
        raw = build_request("BillInquiry", NS, {"AccountNo": "1"})
        assert b'xmlns="urn:aquaco:billing"' in raw


class TestParseResponse:
    def test_reads_name_and_trimmed_fields(self) -> None:
        message = parse_response(REPLY)
        assert message.name == "BillInquiryResponse"
        assert message.fields == {"ResultCode": "0", "AmountDue": "120.50"}

    def test_soap_fault_raises_with_code_and_text(self) -> None:
        fault = (
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>'
            "<soap:Fault><faultcode>soap:Server</faultcode><faultstring>boom</faultstring></soap:Fault>"
            "</soap:Body></soap:Envelope>"
        ).encode()
        with pytest.raises(SoapFaultError) as caught:
            parse_response(fault)
        assert caught.value.faultcode == "soap:Server"
        assert caught.value.faultstring == "boom"
        assert isinstance(caught.value, XmlError)  # callers can catch the base class too

    @pytest.mark.parametrize(
        "raw",
        [
            b"",
            b"not xml at all",
            b"<html>this is not SOAP</html>",
            b"<a><b></a>",  # not well formed
            b'<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"/>',  # no Body
            b'<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body/></soap:Envelope>',
        ],
    )
    def test_rejects_anything_that_is_not_a_soap_reply(self, raw: bytes) -> None:
        with pytest.raises(XmlError):
            parse_response(raw)


class TestDangerousXml:
    """Entity tricks ("billion laughs", external files) must be refused before parsing."""

    BILLION_LAUGHS = (
        b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">'
        b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">]>'
        b"<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
        b"<soap:Body><R><ResultCode>&lol2;</ResultCode></R></soap:Body></soap:Envelope>"
    )
    EXTERNAL_ENTITY = (
        b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        b"<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
        b"<soap:Body><R><ResultCode>&xxe;</ResultCode></R></soap:Body></soap:Envelope>"
    )

    def test_entity_expansion_is_rejected(self) -> None:
        with pytest.raises(XmlError, match="DTD"):
            parse_response(self.BILLION_LAUGHS)

    def test_external_entity_is_rejected(self) -> None:
        with pytest.raises(XmlError, match="DTD"):
            parse_response(self.EXTERNAL_ENTITY)

    def test_dtd_hidden_behind_utf16_encoding_is_rejected(self) -> None:
        raw = self.EXTERNAL_ENTITY.decode().replace('encoding="UTF-8"', "").encode("utf-16")
        with pytest.raises(XmlError):
            parse_response(raw)
