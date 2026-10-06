import csv


def missing_txns(filename):
    transaction_numbers = []

    with open(filename, newline='') as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            transaction_numbers.append(int(row['transaction_number']))

    min_txn = min(transaction_numbers)
    max_txn = max(transaction_numbers)

    full_set = set(range(min_txn, max_txn + 1))
    txn_set = set(transaction_numbers)

    missing_txns = sorted(full_set - txn_set)
    if len(missing_txns) == 0: 
        print(f"\n no Missing transactios b/w {min_txn} and {max_txn}" )
        return
    print(f"\n {len(missing_txns)} Missing transactios b/w {min_txn} and {max_txn}" )
    print("\nMissing transaction numbers:", missing_txns)

print("\nchecking order 1")
missing_txns("data/orders1.csv")
print("\n-------------------------------\n")


print("checking order 2")
missing_txns("data/orders2.csv")
print("\n-------------------------------\n")


print("\nchecking order 3")
missing_txns("data/orders3.csv")
print("\n-------------------------------\n")