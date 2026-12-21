-- Run this after creating the users table.
-- Expense rows have no category; Savings rows use one of the four categories.

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    amount DECIMAL(12,2) NOT NULL,
    transaction_type ENUM('Expense', 'Savings') NOT NULL,
    category ENUM('Food', 'Family', 'Earning', 'Others') DEFAULT NULL,
    description VARCHAR(500) DEFAULT NULL,
    transaction_date DATE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_user_transactions
        FOREIGN KEY (user_id) REFERENCES users(user_id)
        ON DELETE CASCADE,
    INDEX idx_user_date (user_id, transaction_date),
    INDEX idx_user_category (user_id, category)
);
