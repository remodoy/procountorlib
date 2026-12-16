import unittest

from procountorlib.procountorlib import BusinessPartner, BusinessPartnerPaymentInfo


class BusinessPartnerPaymentInfoTest(unittest.TestCase):
    def test_without_factoring_contract_id(self):
        info = BusinessPartnerPaymentInfo.from_dict({
            "paymentMethod": "BANK_TRANSFER",
            "bankAccount": "FI4950009420028730",
        })
        self.assertIsNone(info.factoringContractId)
        self.assertEqual(info.payment_method, "BANK_TRANSFER")
        self.assertEqual(info.bankAccount, "FI4950009420028730")
        self.assertNotIn("factoringContractId", info.as_dict())

    def test_with_factoring_contract_id(self):
        info = BusinessPartnerPaymentInfo.from_dict({
            "paymentMethod": "BANK_TRANSFER",
            "factoringContractId": 123,
        })
        self.assertEqual(info.factoringContractId, 123)
        self.assertEqual(info.as_dict()["factoringContractId"], 123)

    def test_business_partner_without_factoring_contract_id(self):
        partner = BusinessPartner.from_dict({
            "name": "Toimittaja Oy",
            "type": "SUPPLIER",
            "paymentInfo": {
                "paymentMethod": "BANK_TRANSFER",
                "bankAccount": "FI4950009420028730",
            },
        })
        self.assertEqual(partner.payment_info.bankAccount, "FI4950009420028730")
        self.assertIsNone(partner.payment_info.factoringContractId)


if __name__ == "__main__":
    unittest.main()
