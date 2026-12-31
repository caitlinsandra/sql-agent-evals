import os
from dotenv import load_dotenv

load_dotenv()

DATABASES = {
    "beauty": {
        "name": "Sephora Beauty Products",
        "path": os.getenv("DB_PATH", "beauty.db"),
        "context": """
        This database contains Sephora product information
        and customer reviews.

        The product_info and reviews tables are related
        through product_id.

        Individual customer reviews only cover skincare products.
        Full-size and mini-size products may share identical reviews.
        Distinct catalog products are identified by product_id.
        Product ratings and average individual review ratings
        are different metrics.
        """
    },
    "finance": {
        "name": "BankSim Financial Transactions",
        "path": os.getenv("FINANCE_DB_PATH", "finance.db"),
        "context": """
        This database contains simulated financial transactions
        from the BankSim dataset.

        Each row in the transactions table represents a transaction.
        Customer and merchant columns contain identifiers.
        The step column represents a simulation time step.
        The age column contains categorical age groups, not exact ages.
        The amount column represents the transaction amount.
        The fraud column is binary: 1 indicates fraud and
        0 indicates a legitimate transaction.

        Categorical string values may contain literal single quotes.
        Inspect actual stored values before applying filters.
        """
    }
}


def get_database(database_name: str) -> dict:
    if database_name not in DATABASES:
        raise ValueError(f"Unknown database: {database_name}")

    return DATABASES[database_name]