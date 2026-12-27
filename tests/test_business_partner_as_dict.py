import copy
import unittest
from decimal import Decimal

import simplejson

from procountorlib.procountorlib import (
    BusinessPartner,
    BusinessPartnerBasicInfo,
    BusinessPartnerPaymentInfo,
    Currency,
    PartnerType,
    PaymentMethod,
)

ADDRESS = {"name": "Asiakas Oy", "street": "Katu 1", "zip": "00100", "city": "Helsinki", "country": "FINLAND"}

PARTNER = {
    "id": 34,
    "name": "Asiakas Oy",
    "type": "CUSTOMER",
    "address": ADDRESS,
    "billingAddress": dict(ADDRESS, name="Laskutus"),
    "deliveryAddress": dict(ADDRESS, name="Toimitus"),
    "invoicingInfo": {"customerNumber": "1001", "invoiceChannel": "EMAIL", "language": "FINNISH"},
    "paymentInfo": {
        "paymentMethod": "BANK_TRANSFER",
        "currency": "EUR",
        "paymentTermDays": "14",
        "penalInterestRate": Decimal("11.5"),
    },
    "registryInfo": {"active": True, "phone": "0401234567"},
    "version": "2026-10-08T10:14:03",
}


class BusinessPartnerAsDictTest(unittest.TestCase):
    def test_round_trip(self):
        data = BusinessPartner.from_dict(copy.deepcopy(PARTNER)).as_dict()
        self.assertEqual(data, PARTNER)
        simplejson.dumps(data, use_decimal=True)

    def test_enum_members(self):
        partner = BusinessPartner(
            name="Asiakas Oy",
            partner_type=PartnerType.CUSTOMER,
            payment_info=BusinessPartnerPaymentInfo(
                payment_method=PaymentMethod.BANK_TRANSFER, currency=Currency.EUR,
            ),
        )
        self.assertEqual(partner.as_dict(), {
            "name": "Asiakas Oy",
            "type": "CUSTOMER",
            "paymentInfo": {"paymentMethod": "BANK_TRANSFER", "currency": "EUR"},
        })

    def test_basic_info_round_trip(self):
        data = {key: PARTNER[key] for key in (
            "id", "name", "type", "billingAddress", "invoicingInfo", "registryInfo", "version",
        )}
        self.assertEqual(BusinessPartnerBasicInfo.from_dict(data).as_dict(), data)


if __name__ == "__main__":
    unittest.main()
