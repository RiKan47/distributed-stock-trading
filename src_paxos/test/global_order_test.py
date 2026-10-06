import csv

def check_order_and_missing_txns(file_path):
    previous_txn = -1
    issues_found = False

    with open(file_path, 'r') as file:
        reader = csv.reader(file)
        next(reader)  # skip header

        for row in reader:
            txn_number = int(row[0])
            expected_txn = previous_txn + 1

            if txn_number != expected_txn:
                print(f"Issue detected: expected txn {expected_txn}, but got {txn_number}")
                issues_found = True

            previous_txn = txn_number

    if not issues_found:
        print("All transactions are in correct order with no missing transactions.")

# Run the check
print("\nchecking order 1....")
check_order_and_missing_txns("data/orders1.csv")
print("\nchecking order 2....")
check_order_and_missing_txns("data/orders2.csv")
print("\nchecking order 3...")
check_order_and_missing_txns("data/orders3.csv")
