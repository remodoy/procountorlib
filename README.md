# Python Procountor Library

A Python library for interacting with the Procountor API.

## Installation

```bash
pip install git+https://github.com/remodoy/procountorlib.git
```

## Usage

```python
p = ProcountorAPIClient(
    redirect_uri="https://myapp.example.com/callback",
    client_id="myclientid",
    client_secret="myclientsecret",
)
# Login using M2M API Key
p.login_m2m(api_key="apikey")

# OR with oauth flow
url, expected_state = p.login_oauth_redirect()
# redirect user to redirect url and wait for callback
p.login_oauth_callback(code=code_from_response, state=state_from_response, expected_state=expected_state)

# OR use existing oauth tokens
p.set_access_token(access_token="your_access_token", refresh_token="your_refresh_token")
p.refresh_access_token_if_needed()

# Execute API Calls
p.get_products()

```

### Updating a product

Procountor replaces the whole product on update, and fields that are `None` are cleared.
Fetch the product with `get_products` right before the update, so that its other
details are kept. `code` matches substrings, so pick the product by its id:

```python
product = next(item for item in p.get_products(code="ABC") if item.id == product_id)
product.active = False
p.put_product(product)
```

Notes on VAT:

- If `vat` is `None`, Procountor sets it to 0.
- Procountor rejects a sales product that has a non-zero `vat` but no `vat_status` (error 400),
  even when neither is being changed. Some existing products may be in that state. Set the
  correct `vat_status` on them before updating.

### Updating a default dimension

The default dimensions of products and business partners are updated one dimension at a time.
The given items replace all current items of that dimension:

```python
p.put_business_partner_default_dimension(partner_id, DefaultDimension(id=dimension_id, items=[
    DefaultDimensionItem(code_name="Sales", percent=Decimal("60.5")),
    DefaultDimensionItem(code_name="Support", percent=Decimal("39.5")),
]))
```

An empty `items` list removes the default. Otherwise Procountor rejects the update (error 400)
unless the percents add up to exactly 100 with at most four decimals, and each `code_name` is
an active item of the dimension, in the same letter case.

### Selecting the verifiers and acceptors of an invoice

Purchase, travel and expense invoices can be given verifiers and acceptors when they are created:

```python
invoice.approval_information = InvoiceApprovalInformation(
    verifiers=[InvoiceCheckerInformation(user_id=verifier_id)],
    acceptors=[InvoiceCheckerInformation(user_id=acceptor_id)],
)
p.post_invoice(invoice)
```

If `approval_information` is `None`, Procountor sets the users of the company's default circulation
on the invoice. If only `verifiers` or only `acceptors` is given, the other one is left empty and does
not get the default. A fetched invoice has the verifiers and acceptors that
Procountor returned, and they are sent along if it is posted as a new invoice.

`get_invoice_circulation_settings` returns the users of the company's default circulation. Other
users who have the right to verify or approve invoices are not included. To offer more users for
selection, add them to a verifier list in Procountor and fetch the list:

```python
for item in p.get_verifier_lists():
    verifier_list = p.get_verifier_list(item.id)
    for verifier in verifier_list.verifiers:
        print(verifier.user_id, verifier.firstname, verifier.surname)
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Disclaimer

This library is not officially affiliated with Procountor. Use at your own risk.
Always refer to the official Procountor API [documentation](https://dev.procountor.com/api-reference/) for the most accurate and up-to-date information.

