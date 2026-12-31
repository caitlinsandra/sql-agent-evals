import pandas as pd
import sqlite3

df = pd.read_csv("BankSim.csv")

conn = sqlite3.connect("finance.db")

df.to_sql(
    "transactions",
    conn,
    if_exists="replace",
    index=False
)

conn.close()

print(f"Imported {len(df):,} transactions")
print(df.head())
print(df.dtypes)