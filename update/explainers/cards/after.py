def total(orders):
    # Add up what was paid
    amount = 0
    for order in orders:
        if order["refunded"]:
            continue
        amount += order["price"]
    return round(amount, 2)
