-- Sample e-commerce schema. Column comments are sent to the LLM, so keep them meaningful.
USE shop;

CREATE TABLE customers (
    customer_id  INT PRIMARY KEY,
    name         VARCHAR(100) NOT NULL COMMENT 'Customer full name',
    city         VARCHAR(60)  NOT NULL,
    state        VARCHAR(60)  NOT NULL COMMENT 'Indian state',
    signup_date  DATE         NOT NULL COMMENT 'Date the customer registered'
) COMMENT 'Registered customers';

CREATE TABLE products (
    product_id   INT PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    category     VARCHAR(40)  NOT NULL COMMENT 'One of: Electronics, Home & Kitchen, Books, Fashion, Sports',
    unit_price   DECIMAL(10,2) NOT NULL COMMENT 'Current list price in INR'
) COMMENT 'Product catalogue';

CREATE TABLE orders (
    order_id     INT PRIMARY KEY,
    customer_id  INT  NOT NULL,
    order_date   DATE NOT NULL,
    status       ENUM('delivered','shipped','cancelled','returned') NOT NULL
                 COMMENT 'Cancelled orders do NOT count towards revenue',
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    INDEX idx_orders_date (order_date)
) COMMENT 'One row per order';

CREATE TABLE order_items (
    order_item_id INT PRIMARY KEY,
    order_id      INT NOT NULL,
    product_id    INT NOT NULL,
    quantity      INT NOT NULL,
    unit_price    DECIMAL(10,2) NOT NULL COMMENT 'Price actually paid per unit (INR). Revenue = quantity * unit_price',
    FOREIGN KEY (order_id) REFERENCES orders(order_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
) COMMENT 'Line items of each order';
