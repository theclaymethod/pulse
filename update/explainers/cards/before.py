def total(orders):
    # Add up what was paid
    amount = 0
    for order in orders:
        amount += order["price"]
    return amount
