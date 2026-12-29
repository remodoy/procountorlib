import copy
import logging
import unittest
from datetime import date
from unittest import mock

from procountorlib.procountorlib import (
    BusinessPartner,
    BusinessPartnerAddress,
    CounterPartyAddress,
    Country,
    Invoice,
    InvoiceCounterParty,
    InvoicePhysicalAddress,
    InvoiceType,
    ProcountorAPIClient,
    ProcountorAPIException,
    ProcountorAPIValidationError,
)

COMPLETE_ADDRESS = {
    "name": "Asiakas Oy",
    "specifier": "Laskutus",
    "street": "Katu 1",
    "zip": "00100",
    "city": "Helsinki",
    "country": "FINLAND",
    "subdivision": "Uusimaa",
}


PAYMENT_INFO = {
    "paymentMethod": "FOREIGN_PAYMENT",
    "currency": "EUR",
    "bankAccount": {"accountNumber": "AT922011184090155600", "bic": "GIBAATWWXXX"},
    "dueDate": "2026-12-12",
    "currencyRate": 1.0,
    "paymentTermPercentage": 0.0,
}


def partner_data(**extra):
    data = {"id": 1, "name": "Asiakas Oy", "type": "CUSTOMER"}
    data.update(extra)
    return data


def invoice_data(**extra):
    data = {
        "id": 1,
        "type": "SALES_INVOICE",
        "status": "UNFINISHED",
        "date": "2026-11-26",
        "invoiceRows": [],
        "vatStatus": 1,
        "invoiceChannel": "EMAIL",
        "discountPercent": 0,
        "language": "FINNISH",
    }
    data.update(extra)
    return data


class BusinessPartnerAddressTest(unittest.TestCase):
    def test_complete_address(self):
        address = BusinessPartnerAddress.from_dict(COMPLETE_ADDRESS)
        self.assertEqual(address.name, "Asiakas Oy")
        self.assertEqual(address.specifier, "Laskutus")
        self.assertEqual(address.street, "Katu 1")
        self.assertEqual(address.zip, "00100")
        self.assertEqual(address.city, "Helsinki")
        self.assertEqual(address.country, Country.FINLAND)
        self.assertEqual(address.subdivision, "Uusimaa")
        self.assertEqual(address.as_dict(), COMPLETE_ADDRESS)

    def test_address_without_name(self):
        address = BusinessPartnerAddress.from_dict({"street": "Katu 1", "country": None})
        self.assertIsNone(address.name)
        self.assertEqual(address.street, "Katu 1")
        self.assertIsNone(address.country)
        self.assertEqual(address.as_dict(), {"street": "Katu 1"})


class BusinessPartnerTest(unittest.TestCase):
    def test_complete_addresses(self):
        partner = BusinessPartner.from_dict(partner_data(
            address=copy.deepcopy(COMPLETE_ADDRESS),
            billingAddress=copy.deepcopy(COMPLETE_ADDRESS),
            deliveryAddress=copy.deepcopy(COMPLETE_ADDRESS),
        ))
        for address in (partner.address, partner.billing_address, partner.delivery_address):
            self.assertEqual(address.as_dict(), COMPLETE_ADDRESS)

    def test_missing_addresses(self):
        partner = BusinessPartner.from_dict(partner_data())
        self.assertIsNone(partner.address)
        self.assertIsNone(partner.billing_address)
        self.assertIsNone(partner.delivery_address)

    def test_empty_addresses(self):
        all_null = {key: None for key in COMPLETE_ADDRESS}
        for empty in ({}, None, all_null, {"name": ""}):
            with self.subTest(empty=empty):
                partner = BusinessPartner.from_dict(partner_data(
                    address=empty, billingAddress=empty, deliveryAddress=empty,
                ))
                self.assertIsNone(partner.address)
                self.assertIsNone(partner.billing_address)
                self.assertIsNone(partner.delivery_address)

    def test_empty_billing_address_keeps_address(self):
        partner = BusinessPartner.from_dict(partner_data(
            address=copy.deepcopy(COMPLETE_ADDRESS), billingAddress={},
        ))
        self.assertEqual(partner.address.name, "Asiakas Oy")
        self.assertIsNone(partner.billing_address)

    def test_billing_address_without_name(self):
        partner = BusinessPartner.from_dict(partner_data(
            billingAddress={"street": "Katu 1", "zip": "00100", "city": "Helsinki"},
        ))
        self.assertIsNone(partner.billing_address.name)
        self.assertEqual(partner.billing_address.street, "Katu 1")
        self.assertEqual(partner.billing_address.zip, "00100")
        self.assertEqual(partner.billing_address.city, "Helsinki")
        self.assertIsNone(partner.billing_address.specifier)
        self.assertIsNone(partner.billing_address.country)


class InvoicePhysicalAddressTest(unittest.TestCase):
    def test_complete_address(self):
        address = InvoicePhysicalAddress.from_dict(COMPLETE_ADDRESS)
        self.assertEqual(address.name, "Asiakas Oy")
        self.assertEqual(address.country, Country.FINLAND)
        self.assertEqual(address.as_dict(), COMPLETE_ADDRESS)

    def test_address_without_name(self):
        address = InvoicePhysicalAddress.from_dict({"street": "Katu 1"})
        self.assertIsNone(address.name)
        self.assertEqual(address.street, "Katu 1")
        self.assertEqual(address.as_dict(), {"street": "Katu 1"})

    def test_copy(self):
        address = copy.deepcopy(InvoicePhysicalAddress.from_dict(COMPLETE_ADDRESS))
        self.assertEqual(address.as_dict(), COMPLETE_ADDRESS)


class CounterPartyAddressTest(unittest.TestCase):
    def test_complete_address(self):
        address = CounterPartyAddress.from_dict(COMPLETE_ADDRESS)
        self.assertEqual(address.as_dict(), COMPLETE_ADDRESS)

    def test_name_is_mandatory(self):
        # The API requires name in counterPartyAddress, unlike in other addresses
        data = {key: value for key, value in COMPLETE_ADDRESS.items() if key != "name"}
        with self.assertRaises(ProcountorAPIValidationError):
            CounterPartyAddress.from_dict(data)


class InvoiceCounterPartyTest(unittest.TestCase):
    def test_complete_address_round_trip(self):
        data = {
            "contactPersonName": "Maija Meikäläinen",
            "identifier": "1234567-1",
            "taxCode": "FI12345671",
            "counterPartyAddress": copy.deepcopy(COMPLETE_ADDRESS),
        }
        invoice = Invoice.from_dict(invoice_data(counterParty=copy.deepcopy(data)))
        address = invoice.counter_party.address
        self.assertIsInstance(address, InvoicePhysicalAddress)
        self.assertEqual(address.name, "Asiakas Oy")
        self.assertEqual(address.country, Country.FINLAND)
        self.assertEqual(invoice.as_dict()["counterParty"], data)

    def test_missing_address(self):
        invoice = Invoice.from_dict(invoice_data(counterParty={"identifier": "1234567-1"}))
        self.assertEqual(invoice.counter_party.business_id, "1234567-1")
        self.assertIsNone(invoice.counter_party.address)
        self.assertNotIn("counterPartyAddress", invoice.as_dict()["counterParty"])

    def test_empty_address(self):
        all_null = {key: None for key in COMPLETE_ADDRESS}
        for empty in ({}, None, all_null, {"name": ""}):
            with self.subTest(empty=empty):
                counter_party = InvoiceCounterParty.from_dict({"counterPartyAddress": empty})
                self.assertIsNone(counter_party.address)
                self.assertNotIn("counterPartyAddress", counter_party.as_dict())

    def test_incomplete_address(self):
        # Fields mandatory in a request may be missing from a fetched invoice
        for address in ({"name": "Asiakas Oy"}, {"street": "Katu 1", "city": "Helsinki"}):
            with self.subTest(address=address):
                counter_party = InvoiceCounterParty.from_dict({"counterPartyAddress": address})
                self.assertEqual(counter_party.as_dict()["counterPartyAddress"], address)


class InvoiceTest(unittest.TestCase):
    def test_complete_addresses(self):
        invoice = Invoice.from_dict(invoice_data(
            billingAddress=copy.deepcopy(COMPLETE_ADDRESS),
            deliveryAddress=copy.deepcopy(COMPLETE_ADDRESS),
        ))
        self.assertEqual(invoice.billing_address.as_dict(), COMPLETE_ADDRESS)
        self.assertEqual(invoice.delivery_address.as_dict(), COMPLETE_ADDRESS)

    def test_empty_addresses(self):
        for empty in ({}, None, {"name": None, "street": None}):
            with self.subTest(empty=empty):
                invoice = Invoice.from_dict(invoice_data(
                    billingAddress=empty, deliveryAddress=empty,
                ))
                self.assertIsNone(invoice.billing_address)
                self.assertIsNone(invoice.delivery_address)

    def test_address_without_name(self):
        invoice = Invoice.from_dict(invoice_data(
            billingAddress={"street": "Katu 1"}, deliveryAddress={"city": "Helsinki"},
        ))
        self.assertIsNone(invoice.billing_address.name)
        self.assertEqual(invoice.billing_address.street, "Katu 1")
        self.assertIsNone(invoice.delivery_address.name)
        self.assertEqual(invoice.delivery_address.city, "Helsinki")

    def test_other_than_sales_invoice_without_language(self):
        # Procountor returns language for sales invoices only
        for invoice_type in ("PURCHASE_INVOICE", "TRAVEL_INVOICE", "BILL_OF_CHARGES"):
            for language in ("missing", None):
                with self.subTest(invoice_type=invoice_type, language=language):
                    data = invoice_data(type=invoice_type, paymentInfo=copy.deepcopy(PAYMENT_INFO))
                    if language == "missing":
                        del data["language"]
                    else:
                        data["language"] = language
                    invoice = Invoice.from_dict(data)
                    self.assertEqual(invoice.invoice_type, InvoiceType(invoice_type))
                    self.assertIsNone(invoice.language)
                    self.assertNotIn("language", invoice.as_dict())

    def test_sales_invoice_requires_language(self):
        for language in ("missing", None):
            with self.subTest(language=language):
                data = invoice_data()
                if language == "missing":
                    del data["language"]
                else:
                    data["language"] = language
                with self.assertRaises(ProcountorAPIException):
                    Invoice.from_dict(data)

    def test_invalid_language(self):
        for invoice_type in (InvoiceType.SALES_INVOICE, InvoiceType.PURCHASE_INVOICE):
            with self.subTest(invoice_type=invoice_type):
                fetched = Invoice.from_dict(invoice_data(paymentInfo=copy.deepcopy(PAYMENT_INFO)))
                with self.assertRaises(ProcountorAPIException):
                    Invoice(
                        date=fetched.date,
                        rows=[],
                        vat_status=1,
                        extra_info=None,
                        payment_info=fetched.payment_info,
                        invoice_type=invoice_type,
                        language="FINNISH",
                    )

    def test_due_date_is_date(self):
        # A fetched invoice can be turned back to a request
        invoice = Invoice.from_dict(invoice_data(paymentInfo=copy.deepcopy(PAYMENT_INFO)))
        self.assertEqual(invoice.payment_info.due_date, date(2026, 12, 12))
        self.assertEqual(invoice.as_dict()["paymentInfo"]["dueDate"], "2026-12-12")

    def test_row_period_is_dates(self):
        row = {
            "product": "Huolto",
            "quantity": 1,
            "unit": "PIECE",
            "unitPrice": 100,
            "discountPercent": 0,
            "vatPercent": 25.5,
        }
        period = dict(row, startDate="2026-12-01", endDate="2026-12-31")
        invoice = Invoice.from_dict(invoice_data(invoiceRows=[row, period]))
        self.assertIsNone(invoice.rows[0].start_date)
        self.assertIsNone(invoice.rows[0].end_date)
        self.assertEqual(invoice.rows[1].start_date, date(2026, 12, 1))
        self.assertEqual(invoice.rows[1].end_date, date(2026, 12, 31))
        rows = invoice.as_dict()["invoiceRows"]
        self.assertNotIn("startDate", rows[0])
        self.assertEqual(rows[1]["startDate"], "2026-12-01")
        self.assertEqual(rows[1]["endDate"], "2026-12-31")


class GetBusinessPartnerTest(unittest.TestCase):
    def test_debug_logging_and_empty_billing_address(self):
        client = ProcountorAPIClient.__new__(ProcountorAPIClient)
        response = mock.Mock(
            status_code=200,
            content=b'{"id": 1, "name": "Asiakas Oy", "type": "CUSTOMER", "billingAddress": {}}',
        )
        errors = []
        handler = logging.Handler()
        handler.handleError = errors.append
        handler.emit = lambda record: record.getMessage()
        logger = logging.getLogger("ProcountorAPI")
        logger.addHandler(handler)
        old_level = logger.level
        logger.setLevel(logging.DEBUG)
        try:
            with mock.patch.object(client, "get", return_value=response, create=True):
                partner = client.get_business_partner(1)
        finally:
            logger.setLevel(old_level)
            logger.removeHandler(handler)
        self.assertIsNone(partner.billing_address)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
