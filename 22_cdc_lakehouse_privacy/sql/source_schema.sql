CREATE SCHEMA IF NOT EXISTS shop;

CREATE TABLE shop.customers (
    customer_id bigint PRIMARY KEY,
    email       text,
    full_name   text,
    phone       text,
    region      text        NOT NULL,
    segment     text        NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE shop.orders (
    order_id    bigint PRIMARY KEY,
    customer_id bigint      NOT NULL REFERENCES shop.customers,
    status      text        NOT NULL,
    currency    text        NOT NULL DEFAULT 'USD',
    ordered_at  timestamptz NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE shop.order_lines (
    order_id    bigint        NOT NULL REFERENCES shop.orders ON DELETE CASCADE,
    line_no     bigint        NOT NULL,
    sku         text          NOT NULL,
    quantity    bigint        NOT NULL,
    unit_price  numeric(12,2) NOT NULL,
    PRIMARY KEY (order_id, line_no)
);

CREATE TABLE shop.payments (
    payment_id  bigint PRIMARY KEY,
    order_id    bigint        NOT NULL REFERENCES shop.orders,
    amount      numeric(12,2) NOT NULL,
    paid_at     timestamptz   NOT NULL
);

CREATE PUBLICATION shop_cdc FOR TABLE shop.customers, shop.orders, shop.order_lines, shop.payments;
