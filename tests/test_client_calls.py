import copy
import logging
import socket
import threading
import unittest
from datetime import date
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
    CirculationSettings,
    CompanyBankAccountBasicInfo,
    Currency,
    DefaultDimension,
    DefaultDimensionItem,
    Invoice,
    InvoiceApprovalInformation,
    InvoiceCheckerInformation,
    InvoiceLanguage,
    ProcountorAPIClient,
    ProcountorAPIException,
    ProcountorAPIValidationError,
    Product,
    ProductGroup,
    ProductLocalization,
    ProductType,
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

PRODUCT = {
    "id": 12,
    "type": "SALES",
    "name": "Konsultointi",
    "code": "K-1",
    "unit": "HOUR",
    "discount": 5.5,
    "price": 12.34,
    "vat": 25.5,
    "active": True,
    "defaultAccount": "3000",
    "vatStatus": 1,
    "currency": "EUR",
    "productLocalizations": [
        {"language": "ENGLISH", "productName": "Consulting"},
        {"language": "SWEDISH", "productName": "Konsultering"},
    ],
    "productGroupId": 5,
}

TRAVEL_PRODUCT = dict(
    PRODUCT, id=13, type="TRAVEL", startDate="2026-01-01", endDate="2026-12-31", bookkeepingAccount="7800",
)

PURCHASE_INVOICE = {
    "id": 55,
    "type": "PURCHASE_INVOICE",
    "status": "UNFINISHED",
    "date": "2026-12-12",
    "invoiceRows": [],
    "vatStatus": 1,
    "invoiceChannel": "EMAIL",
    "discountPercent": 0,
    "paymentInfo": {
        "paymentMethod": "BANK_TRANSFER",
        "currency": "EUR",
        "dueDate": "2026-12-26",
        "currencyRate": 1,
        "bankAccount": {"accountNumber": "FI2112345600000785"},
    },
    "extraInfo": {"accountingByRow": True, "unitPricesIncludeVat": False},
}

CIRCULATION_SETTINGS = {
    "useForPurchaseInvoices": True,
    "useForTravelAndExpenseInvoices": False,
    "maxVerifiers": 9,
    "maxAcceptors": 8,
    "verifiers": [
        {"userId": 1, "firstname": "Testi", "surname": "Tarkastaja", "orderNo": 1},
        {"userId": 2, "firstname": "Toinen", "surname": "Tarkastaja", "orderNo": 2},
    ],
    "acceptors": [{"userId": 3, "firstname": "Testi", "surname": "Hyväksyjä", "orderNo": 1}],
}

PRODUCT_GROUP = {"id": 5, "name": "Palvelut", "type": "SALES"}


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


class InvoiceApprovalInformationTest(ClientCallTest):
    def post(self, approval_information):
        invoice = Invoice.from_dict(PURCHASE_INVOICE)
        invoice.approval_information = approval_information
        self.respond("POST", "/invoices", 200, PURCHASE_INVOICE)
        self.client.post_invoice(invoice)
        return self.requests[-1]["body"]

    def test_post_sends_checkers(self):
        body = self.post(InvoiceApprovalInformation(
            verifiers=[InvoiceCheckerInformation(user_id=1)],
            acceptors=[InvoiceCheckerInformation(user_id=2)],
        ))
        self.assertEqual(body["invoiceApprovalInformation"], {
            "verifiers": [{"userId": 1}],
            "acceptors": [{"userId": 2}],
        })

    def test_missing_checkers_are_not_sent(self):
        for approval_information in (None, InvoiceApprovalInformation()):
            with self.subTest(approval_information=approval_information):
                self.assertNotIn("invoiceApprovalInformation", self.post(approval_information))

    def test_missing_and_empty_list_differ(self):
        body = self.post(InvoiceApprovalInformation(verifiers=[InvoiceCheckerInformation(user_id=1)]))
        self.assertEqual(body["invoiceApprovalInformation"], {"verifiers": [{"userId": 1}]})
        body = self.post(InvoiceApprovalInformation(verifiers=[]))
        self.assertEqual(body["invoiceApprovalInformation"], {"verifiers": []})

    def test_get_invoice(self):
        self.respond("GET", "/invoices/55", 200, dict(PURCHASE_INVOICE, invoiceApprovalInformation={
            "verifiers": [{"userId": 1, "substituteUserId": 4, "eventPerformed": "2026-12-13"}],
            "acceptors": [{"userId": 2}],
        }))

        invoice = self.client.get_invoice(55)

        verifier = invoice.approval_information.verifiers[0]
        self.assertEqual(verifier.user_id, 1)
        self.assertEqual(verifier.substitute_user_id, 4)
        self.assertEqual(verifier.event_performed, date(2026, 12, 13))
        acceptor = invoice.approval_information.acceptors[0]
        self.assertEqual(acceptor.user_id, 2)
        self.assertIsNone(acceptor.substitute_user_id)
        self.assertIsNone(acceptor.event_performed)
        # Read-only fields are not sent back
        self.assertEqual(invoice.as_dict()["invoiceApprovalInformation"], {
            "verifiers": [{"userId": 1}],
            "acceptors": [{"userId": 2}],
        })

    def test_get_invoice_without_checkers(self):
        for extra in ({}, {"invoiceApprovalInformation": None}):
            with self.subTest(extra=extra):
                self.respond("GET", "/invoices/55", 200, dict(PURCHASE_INVOICE, **extra))
                self.assertIsNone(self.client.get_invoice(55).approval_information)


class CirculationSettingsTest(ClientCallTest):
    PATH = "/company/invoicecirculation/settings"

    def test_get(self):
        # Settings that the library does not support are ignored
        self.respond("GET", self.PATH, 200, dict(CIRCULATION_SETTINGS, reminderInterval="ONLY_ONCE"))

        settings = self.client.get_invoice_circulation_settings()

        self.assertEqual(self.requests[0]["method"], "GET")
        self.assertEqual(self.requests[0]["url"], API_URL + self.PATH)
        self.assertIsInstance(settings, CirculationSettings)
        self.assertIs(settings.use_for_purchase_invoices, True)
        self.assertIs(settings.use_for_travel_and_expense_invoices, False)
        self.assertEqual([v.user_id for v in settings.verifiers], [1, 2])
        self.assertEqual(settings.acceptors[0].surname, "Hyväksyjä")
        self.assertEqual(settings.as_dict(), CIRCULATION_SETTINGS)

    def test_get_without_users(self):
        self.respond("GET", self.PATH, 200, {"useForPurchaseInvoices": False})
        settings = self.client.get_invoice_circulation_settings()
        self.assertEqual(settings.verifiers, [])
        self.assertEqual(settings.acceptors, [])

    def test_failures(self):
        for status, data, message in (
            (403, FORBIDDEN, "(403)"),
            (204, None, "Failed to get invoice circulation settings: "),
        ):
            with self.subTest(status=status):
                self.respond("GET", self.PATH, status, data)
                with self.assertRaises(ProcountorAPIException) as context:
                    self.client.get_invoice_circulation_settings()
                self.assertIn(message, str(context.exception))


class VerifierListTest(ClientCallTest):
    PATH = "/company/invoicecirculation/verifierlists"

    def test_get_lists(self):
        data = [
            {"id": 5, "name": "Tarkastajat", "verifiers": [1, 2], "acceptors": [3]},
            {"id": 6, "name": "Tyhjä", "verifiers": [], "acceptors": []},
        ]
        self.respond("GET", self.PATH, 200, data)

        lists = self.client.get_verifier_lists()

        self.assertEqual(self.requests[0]["method"], "GET")
        self.assertEqual(self.requests[0]["url"], API_URL + self.PATH)
        self.assertEqual(lists[0].verifiers, [1, 2])
        self.assertEqual([item.as_dict() for item in lists], data)

    def test_get_list(self):
        data = {
            "id": 5,
            "name": "Tarkastajat",
            "verifiers": CIRCULATION_SETTINGS["verifiers"],
            "acceptors": CIRCULATION_SETTINGS["acceptors"],
        }
        self.respond("GET", self.PATH + "/5", 200, data)

        verifier_list = self.client.get_verifier_list(5)

        self.assertEqual(self.requests[0]["method"], "GET")
        self.assertEqual(self.requests[0]["url"], API_URL + self.PATH + "/5")
        self.assertEqual(verifier_list.verifiers[1].firstname, "Toinen")
        self.assertEqual(verifier_list.as_dict(), data)

    def test_failures(self):
        calls = (
            (self.client.get_verifier_lists, "Failed to get verifier lists: "),
            (lambda: self.client.get_verifier_list(5), "Failed to get verifier list 5: "),
        )
        for call, unexpected_status_message in calls:
            for status, data, message in ((404, NOT_FOUND, "(404)"), (204, None, unexpected_status_message)):
                with self.subTest(message=message):
                    self.respond("GET", self.PATH, status, data)
                    with self.assertRaises(ProcountorAPIException) as context:
                        call()
                    self.assertIn(message, str(context.exception))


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


class BusinessPartnerDefaultDimensionsTest(ClientCallTest):
    PATH = "/businesspartners/34/defaults/dimensions"

    def test_get_default_dimensions(self):
        empty = {"id": 9, "name": "Henkilö", "items": []}
        self.respond("GET", self.PATH, 200, [DEFAULT_DIMENSION_LIST_ITEM, empty])

        dimensions = self.client.get_business_partner_default_dimensions(34)

        self.assertEqual(self.requests[0]["method"], "GET")
        self.assertEqual(self.requests[0]["url"], API_URL + self.PATH)
        self.assertIsInstance(dimensions[0], DefaultDimension)
        self.assertIsInstance(dimensions[0].items[0].percent, Decimal)
        self.assertEqual([d.as_dict() for d in dimensions], [DEFAULT_DIMENSION_LIST_ITEM, empty])

    def test_get_default_dimension(self):
        self.respond("GET", self.PATH + "/7", 200, DEFAULT_DIMENSION)

        dimension = self.client.get_business_partner_default_dimension(34, 7)

        self.assertEqual(self.requests[0]["method"], "GET")
        self.assertEqual(self.requests[0]["url"], API_URL + self.PATH + "/7")
        self.assertEqual(dimension.as_dict(), DEFAULT_DIMENSION)

    def test_put_default_dimension(self):
        self.respond("PUT", self.PATH + "/7", 200, DEFAULT_DIMENSION)
        dimension = DefaultDimension(id=7, items=[
            DefaultDimensionItem(code_name="Myynti", percent=Decimal("60.5")),
            DefaultDimensionItem(code_name="Tuotanto", percent=Decimal("39.5")),
        ])

        updated = self.client.put_business_partner_default_dimension(34, dimension)

        self.assertEqual(self.requests[0]["method"], "PUT")
        self.assertEqual(self.requests[0]["url"], API_URL + self.PATH + "/7")
        self.assertEqual(self.requests[0]["body"], {
            "id": 7,
            "items": [
                {"codeName": "Myynti", "percent": 60.5},
                {"codeName": "Tuotanto", "percent": 39.5},
            ],
        })
        self.assertEqual(updated.as_dict(), DEFAULT_DIMENSION)

    def test_put_empty_items_removes_default(self):
        self.respond("PUT", self.PATH + "/7", 200, {"id": 7, "name": "Kustannuspaikka", "items": []})

        updated = self.client.put_business_partner_default_dimension(34, DefaultDimension(id=7, items=[]))

        self.assertEqual(self.requests[0]["body"], {"id": 7, "items": []})
        self.assertEqual(updated.items, [])

    def test_failures(self):
        dimension = DefaultDimension(id=7, items=[])
        calls = (
            (lambda: self.client.get_business_partner_default_dimensions(34),
             "Failed to get default dimensions of business partner 34: "),
            (lambda: self.client.get_business_partner_default_dimension(34, 7),
             "Failed to get default dimension 7 of business partner 34: "),
            (lambda: self.client.put_business_partner_default_dimension(34, dimension),
             "Failed to update default dimension 7 of business partner 34: "),
        )
        for call, unexpected_status_message in calls:
            for status, data, message in ((404, NOT_FOUND, "(404)"), (204, None, unexpected_status_message)):
                with self.subTest(message=message):
                    self.respond("GET", self.PATH, status, data)
                    with self.assertRaises(ProcountorAPIException) as context:
                        call()
                    self.assertIn(message, str(context.exception))


class ProductTest(ClientCallTest):
    def respond_products(self, *products):
        self.respond("GET", "/products", 200, {
            "results": list(products),
            "meta": {"pageNumber": 0, "pageSize": 200, "resultCount": len(products)},
        })

    def test_get_change_and_put_keeps_other_fields(self):
        for data in (PRODUCT, TRAVEL_PRODUCT):
            with self.subTest(type=data["type"]):
                self.requests.clear()
                self.respond_products(dict(data, version="2026-12-24T20:59:03"))
                expected = dict(data, active=False, productGroupId=6)
                self.respond("PUT", f"/products/{data['id']}", 200, expected)

                product = self.client.get_products(type=ProductType(data["type"]))[0]
                product.active = False
                product.product_group_id = 6
                updated = self.client.put_product(product)

                self.assertEqual(self.requests[0]["params"]["includeLocalizations"], "true")
                self.assertEqual(self.requests[1]["method"], "PUT")
                self.assertEqual(self.requests[1]["url"], f"{API_URL}/products/{data['id']}")
                self.assertEqual(self.requests[1]["body"], expected)
                self.assertFalse(updated.active)
                self.assertEqual(updated.price, Decimal("12.34"))
                self.assertIsInstance(updated.price, Decimal)

    def test_localizations(self):
        product = Product.from_dict(PRODUCT)
        self.assertIsInstance(product.product_localizations[0], ProductLocalization)
        self.assertEqual(product.product_localizations[0].language, InvoiceLanguage.ENGLISH)
        self.assertEqual(product.product_localizations[0].product_name, "Consulting")
        product.product_localizations = None
        self.assertNotIn("productLocalizations", product.as_dict())

    def test_incomplete_localization(self):
        localizations = [{"language": "ENGLISH"}, {"productName": "Konsultering"}]
        self.respond_products(dict(PRODUCT, productLocalizations=localizations))
        product = self.client.get_products()[0]
        self.assertIsNone(product.product_localizations[0].product_name)
        self.assertEqual(product.as_dict()["productLocalizations"], localizations)

    def test_trailing_zeros_are_not_sent(self):
        for value, expected in (("12.340000", "12.34"), ("100.000000", "100"), ("0.000000", "0"),
                                ("12.345000", "12.345")):
            with self.subTest(value=value):
                number = Decimal(value)
                data = Product.from_dict(dict(PRODUCT, price=number, discount=number, vat=number)).as_dict()
                self.assertEqual([str(data[key]) for key in ("price", "discount", "vat")], [expected] * 3)

    def test_put_without_id(self):
        product = Product.from_dict(PRODUCT)
        product.id = None
        with self.assertRaises(ProcountorAPIValidationError):
            self.client.put_product(product)
        self.assertEqual(self.requests, [])

    def test_post_returns_decimals(self):
        self.respond("POST", "/products", 200, PRODUCT)
        self.assertIsInstance(self.client.post_product(Product.from_dict(PRODUCT)).price, Decimal)

    def test_delete(self):
        self.respond("DELETE", "/products/12", 204, None)
        self.assertIsNone(self.client.delete_product(12))
        self.assertEqual(self.requests[0]["method"], "DELETE")
        self.assertEqual(self.requests[0]["url"], API_URL + "/products/12")


class ProductGroupTest(ClientCallTest):
    def test_get_without_groups(self):
        # The API leaves the key out when there are no groups
        self.respond("GET", "/products/groups", 200, {})
        self.assertEqual(self.client.get_product_groups(type=ProductType.PURCHASE), [])

    def test_put_sends_only_name(self):
        self.respond("PUT", "/products/groups/5", 200, PRODUCT_GROUP)

        updated = self.client.put_product_group(ProductGroup.from_dict(PRODUCT_GROUP))

        self.assertEqual(self.requests[0]["method"], "PUT")
        self.assertEqual(self.requests[0]["url"], API_URL + "/products/groups/5")
        self.assertEqual(self.requests[0]["body"], {"name": "Palvelut"})
        self.assertEqual(updated.as_dict(), PRODUCT_GROUP)

    def test_put_without_id(self):
        with self.assertRaises(ProcountorAPIValidationError):
            self.client.put_product_group(ProductGroup(id=None, name="Palvelut", type=ProductType.SALES))
        self.assertEqual(self.requests, [])

    def test_delete(self):
        self.respond("DELETE", "/products/groups/5", 204, None)
        self.assertIsNone(self.client.delete_product_group(5))
        self.assertEqual(self.requests[0]["method"], "DELETE")
        self.assertEqual(self.requests[0]["url"], API_URL + "/products/groups/5")


class ProductErrorTest(ClientCallTest):
    def test_errors(self):
        product = Product.from_dict(PRODUCT)
        group = ProductGroup.from_dict(PRODUCT_GROUP)
        calls = (
            (lambda: self.client.put_product(product), "Failed to update product 12: "),
            (lambda: self.client.delete_product(12), "Failed to delete product 12: "),
            (lambda: self.client.put_product_group(group), "Failed to update product group 5: "),
            (lambda: self.client.delete_product_group(5), "Failed to delete product group 5: "),
        )
        for call, message in calls:
            for status, data, expected in ((404, NOT_FOUND, "(404)"), (202, None, message)):
                with self.subTest(message=message, status=status):
                    self.respond("PUT", "/products", status, data)
                    with self.assertRaises(ProcountorAPIException) as context:
                        call()
                    self.assertIn(expected, str(context.exception))


class DeleteRetryTest(unittest.TestCase):
    def test_delete_is_not_sent_again_when_response_is_lost(self):
        server = socket.create_server(("127.0.0.1", 0))
        received = []

        def drop_connections():
            while True:
                try:
                    connection, _ = server.accept()
                except OSError:
                    return
                with connection:
                    received.append(connection.recv(65536).split(b" ")[0])

        thread = threading.Thread(target=drop_connections, daemon=True)
        thread.start()
        self.addCleanup(server.close)
        client = ProcountorAPIClient(
            redirect_uri="https://app.example.test/callback",
            client_id="client-id",
            client_secret="client-secret",
            api_url="http://127.0.0.1:%d/api" % server.getsockname()[1],
        )
        client.session.trust_env = False

        with self.assertLogs("ProcountorAPI", level="ERROR"), self.assertRaises(ProcountorAPIException):
            client.delete_product(12)

        self.assertEqual(received, [b"DELETE"])


class ErrorLoggingTest(ClientCallTest):
    def test_credentials_are_not_logged(self):
        response = make_response("DELETE", "/products/12", 404, NOT_FOUND)
        response.request.headers["Authorization"] = "Bearer secret-token"
        response.request.body = "client_secret=secret-value"
        self.responses.append(response)

        with self.assertLogs(level="DEBUG") as logs, self.assertRaises(ProcountorAPIException):
            logging.getLogger("ProcountorAPI").debug("assertLogs needs at least one message")
            self.client.delete_product(12)

        self.assertNotIn("secret-", "".join(logs.output))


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


if __name__ == "__main__":
    unittest.main()
