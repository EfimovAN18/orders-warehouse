CREATE TABLE IF NOT EXISTS orders (
    order_id INTEGER PRIMARY KEY,
    ordered_on TEXT NOT NULL,
    channel TEXT NOT NULL CHECK (channel IN ('web', 'app')),
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    status TEXT NOT NULL CHECK (status IN ('paid', 'cancelled')),
    revision INTEGER NOT NULL CHECK (revision > 0)
);

CREATE VIEW IF NOT EXISTS daily_sales AS
SELECT ordered_on, channel,
       COUNT(*) FILTER (WHERE status = 'paid') AS paid_orders,
       COUNT(*) FILTER (WHERE status = 'cancelled') AS cancelled_orders,
       SUM(CASE WHEN status = 'paid' THEN amount_cents ELSE 0 END) AS revenue_cents
FROM orders
GROUP BY ordered_on, channel;
