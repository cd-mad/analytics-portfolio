"""Generate a synthetic `orders` dataset into data/raw/orders.parquet.

Swap this out for a real public dataset once you pick a portfolio topic.
"""

import numpy as np
import pandas as pd

from analytics_portfolio.config import RAW_DIR

N_ORDERS = 50_000


def main() -> None:
    rng = np.random.default_rng(42)
    dates = pd.to_datetime("2025-01-01") + pd.to_timedelta(rng.integers(0, 730, N_ORDERS), unit="D")
    df = pd.DataFrame(
        {
            "order_id": np.arange(1, N_ORDERS + 1),
            "order_date": dates.date,
            "region": rng.choice(["North America", "Europe", "Asia Pacific"], N_ORDERS, p=[0.5, 0.3, 0.2]),
            "category": rng.choice(["Hardware", "Software", "Services"], N_ORDERS),
            "quantity": rng.integers(1, 10, N_ORDERS),
            "unit_price": rng.gamma(2.0, 40.0, N_ORDERS).round(2),
        }
    )
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out = RAW_DIR / "orders.parquet"
    df.to_parquet(out, index=False)
    print(f"Wrote {len(df):,} rows to {out}")


if __name__ == "__main__":
    main()
