import copy
import unittest
from decimal import Decimal
from unittest import mock

import requests
import simplejson

from procountorlib.procountorlib import (
    AttachmentMetadata,
    AttachmentReferenceType,
    BankAccountAlias,
    BankAccountAliasType,
    BankAccountStatus,
    CheckingEvent,
    CompanyBankAccountBasicInfo,
    Currency,
    DefaultDimension,
    DefaultDimensionItem,
    ProcountorAPIClient,
    ProcountorAPIException,
)

API_URL = "https://api.example.test/api"

FORBIDDEN = {"errors": [{"status": 403, "field": "", "message": "Forbidden"}]}
NOT_FOUND = {"errors": [{"status": 404, "field": "", "message": "Not found"}]}

BANK_ACCOUNT = {
    "id": 101,
    "accountNumber": "12345600000785",
    "iban": "FI2112345600000785",
    "bic": "NDEAFIHH",
    "bankName": "Testipankki",
    "currency": "EUR",
    "defaultForInvoice": True,
    "defaultForPayment": False,
    "status": "ACTIVE",
    "orderNo": 1,
    "version": "2026-12-11T09:30:00.000+02:00",
}

DEFAULT_DIMENSION = {
    "id": 7,
    "name": "Kustannuspaikka",
    "items": [
        {"id": 71, "codeName": "Myynti", "percent": 60.5, "status": True},
        {"id": 72, "codeName": "Tuotanto", "percent": 39.5, "status": True},
    ],
}

DEFAULT_DIMENSION_LIST_ITEM = {
    "id": 7,
    "name": "Kustannuspaikka",
    "items": [
        {"id": 71, "codeName": "Myynti", "percent": 60.5},
        {"id": 72, "codeName": "Tuotanto", "percent": 39.5},
    ],
}


def make_response(method, path, status_code, data):
    """
    Build a requests.Response with a JSON body as the API would return it.
    """
    url = API_URL + path
    response = requests.Response()
    response.status_code = status_code
    response._content = simplejson.dumps(data).encode()
    response.headers["Content-Type"] = "application/json"
    response.url = url
    response.request = requests.Request(method, url).prepare()
    return response


class ClientCallTest(unittest.TestCase):
    """
    Runs client calls against a mocked requests session and records each request.
    """
    def setUp(self):
        self.client = ProcountorAPIClient(
            redirect_uri="https://app.example.test/callback",
            client_id="client-id",
            client_secret="client-secret",
            api_url=API_URL,
        )
        self.requests = []
        self.responses = []

        def record_request(method, url, **kwargs):
            self.requests.append({
                "method": method,
                "url": url,
                "params": copy.deepcopy(kwargs.get("params")),
                "body": simplejson.loads(kwargs["data"]) if kwargs.get("data") else None,
            })
            return self.responses.pop(0)

        patcher = mock.patch.object(self.client.session, "request", side_effect=record_request)
        patcher.start()
        self.addCleanup(patcher.stop)

    def respond(self, method, path, status_code, data):
        self.responses.append(make_response(method, path, status_code, data))


class GetBankAccountsTest(ClientCallTest):
    def test_paginated_bank_accounts(self):
        second = dict(BANK_ACCOUNT, id=102, iban="FI5512345600000786", currency="SEK",
                      defaultForInvoice=False, defaultForPayment=True, status="INACTIVE")
        del second["bic"]
        del second["bankName"]
        self.respond("GET", "/bankaccounts", 200, {
            "results": [BANK_ACCOUNT, second],
            "meta": {"pageNumber": 0, "pageSize": 2, "resultCount": 2},
        })
        self.respond("GET", "/bankaccounts", 200, {
            "results": [dict(BANK_ACCOUNT, id=103)],
            "meta": {"pageNumber": 1, "pageSize": 2, "resultCount": 1},
        })

        accounts = self.client.get_bank_accounts()

        self.assertEqual([r["url"] for r in self.requests], [API_URL + "/bankaccounts"] * 2)
        self.assertEqual([r["params"]["page"] for r in self.requests], [0, 1])
        self.assertEqual(self.requests[0]["params"]["size"], 200)
        self.assertEqual([a.id for a in accounts], [101, 102, 103])
        first = accounts[0]
        self.assertIsInstance(first, CompanyBankAccountBasicInfo)
        self.assertEqual(first.iban, "FI2112345600000785")
        self.assertEqual(first.account_number, "12345600000785")
        self.assertEqual(first.bic, "NDEAFIHH")
        self.assertEqual(first.bank_name, "Testipankki")
        self.assertEqual(first.currency, Currency.EUR)
        self.assertTrue(first.default_for_invoice)
        self.assertFalse(first.default_for_payment)
        self.assertEqual(first.status, BankAccountStatus.ACTIVE)
        self.assertEqual(first.order_no, 1)
        self.assertEqual(first.version, "2026-12-11T09:30:00.000+02:00")
        self.assertEqual(first.as_dict(), BANK_ACCOUNT)
        self.assertIsNone(accounts[1].bic)
        self.assertIsNone(accounts[1].bank_name)
        self.assertEqual(accounts[1].currency, Currency.SEK)
        self.assertEqual(accounts[1].status, BankAccountStatus.INACTIVE)

    def test_currencies_outside_iso_list(self):
        self.respond("GET", "/bankaccounts", 200, {
            "results": [
                BANK_ACCOUNT,
                dict(BANK_ACCOUNT, id=102, currency="CNH"),
                dict(BANK_ACCOUNT, id=103, currency="FIM"),
            ],
            "meta": {"pageNumber": 0, "pageSize": 200, "resultCount": 3},
        })

        accounts = self.client.get_bank_accounts()

        self.assertEqual([a.currency for a in accounts], [Currency.EUR, Currency.CNH, Currency.FIM])

    def test_associated_accounts(self):
        aliases = [
            {"type": "BANKGIRO", "accountNumber": "123-4567"},
            {"type": "PLUSGIRO", "accountNumber": "12345-6"},
        ]
        self.respond("GET", "/bankaccounts", 200, {
            "results": [dict(BANK_ACCOUNT, currency="SEK", associatedAccounts=aliases), BANK_ACCOUNT],
            "meta": {"pageNumber": 0, "pageSize": 200, "resultCount": 2},
        })

        accounts = self.client.get_bank_accounts()

        swedish = accounts[0].associated_accounts
        self.assertEqual([type(alias) for alias in swedish], [BankAccountAlias] * 2)
        self.assertEqual([alias.type for alias in swedish],
                         [BankAccountAliasType.BANKGIRO, BankAccountAliasType.PLUSGIRO])
        self.assertEqual([alias.account_number for alias in swedish], ["123-4567", "12345-6"])
        self.assertEqual(accounts[0].as_dict(), dict(BANK_ACCOUNT, currency="SEK", associatedAccounts=aliases))
        self.assertIsNone(accounts[1].associated_accounts)
        self.assertEqual(accounts[1].as_dict(), BANK_ACCOUNT)

    def test_error_response(self):
        self.respond("GET", "/bankaccounts", 403, FORBIDDEN)
        with self.assertRaises(ProcountorAPIException) as context:
            self.client.get_bank_accounts()
        self.assertIn("(403)", str(context.exception))


class ApproveInvoiceTest(ClientCallTest):
    def test_approve_without_comment(self):
        self.respond("PUT", "/invoices/55/approve", 200, {"message": "Invoice approved"})

        info = self.client.approve_invoice(55)

        self.assertEqual(self.requests[0]["method"], "PUT")
        self.assertEqual(self.requests[0]["url"], API_URL + "/invoices/55/approve")
        self.assertEqual(self.requests[0]["params"], {})
        self.assertIsNone(self.requests[0]["body"])
        self.assertEqual(info.message, "Invoice approved")

    def test_approve_with_comment_and_inventory_update(self):
        self.respond("PUT", "/invoices/55/approve", 200, {"message": "Invoice approved"})

        self.client.approve_invoice(55, CheckingEvent(comment="Tarkistettu"), update_inventory=True)

        self.assertEqual(self.requests[0]["params"], {"updateInventory": "true"})
        self.assertEqual(self.requests[0]["body"], {"comment": "Tarkistettu"})

    def test_error_response(self):
        self.respond("PUT", "/invoices/55/approve", 403, FORBIDDEN)
        with self.assertRaises(ProcountorAPIException) as context:
            self.client.approve_invoice(55)
        self.assertIn("(403)", str(context.exception))

    def test_unexpected_status(self):
        self.respond("PUT", "/invoices/55/approve", 204, None)
        with self.assertRaises(ProcountorAPIException) as context:
            self.client.approve_invoice(55)
        self.assertEqual(str(context.exception), "Approving invoice 55 failed with status 204")


class CheckingEventTest(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(CheckingEvent.from_dict({"comment": "OK"}).as_dict(), {"comment": "OK"})
        self.assertEqual(CheckingEvent().as_dict(), {})


class ProductDefaultDimensionsTest(ClientCallTest):
    def test_get_default_dimensions(self):
        basic = {"id": 8, "name": "Projekti", "items": [{"id": 81, "codeName": "P1", "percent": 100}]}
        empty = {"id": 9, "name": "Henkilö", "items": []}
        self.respond("GET", "/products/12/defaults/dimensions", 200, [DEFAULT_DIMENSION_LIST_ITEM, basic, empty])

        dimensions = self.client.get_product_default_dimensions(12)

        self.assertEqual(self.requests[0]["url"], API_URL + "/products/12/defaults/dimensions")
        self.assertEqual([d.id for d in dimensions], [7, 8, 9])
        first = dimensions[0]
        self.assertIsInstance(first, DefaultDimension)
        self.assertEqual(first.name, "Kustannuspaikka")
        self.assertEqual([i.id for i in first.items], [71, 72])
        self.assertEqual(first.items[0].code_name, "Myynti")
        self.assertEqual(first.items[0].percent, Decimal("60.5"))
        self.assertIsInstance(first.items[0].percent, Decimal)
        self.assertIsNone(first.items[0].status)
        self.assertIsNone(first.items[0].description)
        self.assertEqual(first.as_dict(), DEFAULT_DIMENSION_LIST_ITEM)
        self.assertEqual(dimensions[1].items[0].percent, Decimal("100"))
        self.assertIsInstance(dimensions[1].items[0].percent, Decimal)
        self.assertEqual(dimensions[1].as_dict(), basic)
        self.assertEqual(dimensions[2].items, [])

    def test_get_default_dimension(self):
        self.respond("GET", "/products/12/defaults/dimensions/7", 200, DEFAULT_DIMENSION)

        dimension = self.client.get_product_default_dimension(12, 7)

        self.assertEqual(self.requests[0]["url"], API_URL + "/products/12/defaults/dimensions/7")
        self.assertEqual(dimension.as_dict(), DEFAULT_DIMENSION)

    def test_put_default_dimension(self):
        self.respond("PUT", "/products/12/defaults/dimensions/7", 200, DEFAULT_DIMENSION)
        dimension = DefaultDimension(id=7, items=[
            DefaultDimensionItem(code_name="Myynti", percent=Decimal("60.5")),
            DefaultDimensionItem(code_name="Tuotanto", percent=Decimal("39.5")),
        ])

        updated = self.client.put_product_default_dimension(12, dimension)

        self.assertEqual(self.requests[0]["method"], "PUT")
        self.assertEqual(self.requests[0]["url"], API_URL + "/products/12/defaults/dimensions/7")
        self.assertEqual(self.requests[0]["body"], {
            "id": 7,
            "items": [
                {"codeName": "Myynti", "percent": 60.5},
                {"codeName": "Tuotanto", "percent": 39.5},
            ],
        })
        self.assertEqual(updated.name, "Kustannuspaikka")
        self.assertEqual(updated.items[0].id, 71)

    def test_get_default_dimensions_error_response(self):
        self.respond("GET", "/products/12/defaults/dimensions", 403, FORBIDDEN)
        with self.assertRaises(ProcountorAPIException) as context:
            self.client.get_product_default_dimensions(12)
        self.assertIn("(403)", str(context.exception))

    def test_get_default_dimension_error_response(self):
        self.respond("GET", "/products/12/defaults/dimensions/9", 404, NOT_FOUND)
        with self.assertRaises(ProcountorAPIException) as context:
            self.client.get_product_default_dimension(12, 9)
        self.assertIn("(404)", str(context.exception))

    def test_put_default_dimension_error_response(self):
        self.respond("PUT", "/products/12/defaults/dimensions/9", 404, NOT_FOUND)
        dimension = DefaultDimension(id=9, items=[DefaultDimensionItem(code_name="X", percent=Decimal("100"))])
        with self.assertRaises(ProcountorAPIException) as context:
            self.client.put_product_default_dimension(12, dimension)
        self.assertIn("(404)", str(context.exception))

    def test_unexpected_status(self):
        dimension = DefaultDimension(id=7, items=[])
        calls = (
            (lambda: self.client.get_product_default_dimensions(12),
             "Failed to get default dimensions of product 12: "),
            (lambda: self.client.get_product_default_dimension(12, 7),
             "Failed to get default dimension 7 of product 12: "),
            (lambda: self.client.put_product_default_dimension(12, dimension),
             "Failed to update default dimension 7 of product 12: "),
        )
        for call, message in calls:
            with self.subTest(message=message):
                self.respond("GET", "/products/12/defaults/dimensions", 204, None)
                with self.assertRaises(ProcountorAPIException) as context:
                    call()
                self.assertIn(message, str(context.exception))


class DefaultDimensionItemTest(unittest.TestCase):
    def test_percent_is_decimal(self):
        for percent, expected in ((100, Decimal("100")), (60.5, Decimal("60.5")), (39.4, Decimal("39.4"))):
            with self.subTest(percent=percent):
                item = DefaultDimensionItem.from_dict({"codeName": "Myynti", "percent": percent})
                self.assertIsInstance(item.percent, Decimal)
                self.assertEqual(item.percent, expected)

    def test_description(self):
        data = {"id": 71, "codeName": "Myynti", "percent": 100, "status": True, "description": "Myyntiosasto"}
        self.assertEqual(DefaultDimensionItem.from_dict(data).as_dict(), data)


if __name__ == "__main__":
    unittest.main()


class PostAttachmentTest(ClientCallTest):
    def test_returns_attachment_with_id(self):
        self.respond("POST", "/attachments", 200, {
            "id": 901,
            "name": "invoice.pdf",
            "referenceType": "INVOICE",
            "referenceId": 55,
            "mimeType": "application/pdf",
        })
        metadata = AttachmentMetadata(
            name="invoice.pdf",
            reference_type=AttachmentReferenceType.INVOICE,
            reference_id=55,
            mime_type="application/pdf",
        )

        attachment = self.client.post_attachment(metadata, b"%PDF-1.4")

        self.assertEqual(self.requests[0]["method"], "POST")
        self.assertEqual(self.requests[0]["url"], API_URL + "/attachments")
        self.assertIsInstance(attachment, AttachmentMetadata)
        self.assertEqual(attachment.id, 901)
        self.assertEqual(attachment.name, "invoice.pdf")
        self.assertEqual(attachment.reference_type, AttachmentReferenceType.INVOICE)
        self.assertEqual(attachment.reference_id, 55)
        self.assertEqual(attachment.mime_type, "application/pdf")

    def test_error_response(self):
        self.respond("POST", "/attachments", 403, FORBIDDEN)
        metadata = AttachmentMetadata(
            name="invoice.pdf",
            reference_type=AttachmentReferenceType.INVOICE,
            reference_id=55,
            mime_type="application/pdf",
        )
        with self.assertRaises(ProcountorAPIException):
            self.client.post_attachment(metadata, b"%PDF-1.4")
