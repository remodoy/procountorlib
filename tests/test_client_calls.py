import copy
import unittest
from unittest import mock

import requests
import simplejson

from procountorlib.procountorlib import (
    BankAccountAlias,
    BankAccountAliasType,
    BankAccountStatus,
    CheckingEvent,
    CompanyBankAccountBasicInfo,
    Currency,
    ProcountorAPIClient,
    ProcountorAPIException,
)

API_URL = "https://api.example.test/api"

FORBIDDEN = {"errors": [{"status": 403, "field": "", "message": "Forbidden"}]}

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


if __name__ == "__main__":
    unittest.main()
