# SaveSphere

A personal finance tracker built with Flask, MySQL, HTML, CSS, JavaScript and Chart.js.

## Features
- User registration and login with hashed passwords
- Dashboard with savings balance, savings total and expenses total
- Add Expense or Savings transactions
- Savings categories: Food, Family, Earning, Others
- Expense description is required; expense category is not used
- Red line chart showing expenses only
- Custom date, month and year filters
- Delete transactions

## Database setup
Create the users table:

```sql
CREATE TABLE users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    email VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

Then run [database/schema.sql](database/schema.sql) to create the transactions table.

If you already created the earlier transactions table, update it instead of running the create statement:

```sql
ALTER TABLE transactions
MODIFY COLUMN transaction_type ENUM('Expense', 'Savings') NOT NULL;

ALTER TABLE transactions
MODIFY COLUMN category ENUM('Food', 'Family', 'Earning', 'Others') NULL;

ALTER TABLE transactions
MODIFY COLUMN description VARCHAR(500) NULL;
```

Expense entries use a NULL category and require a description. Savings entries require one of the four categories; their description is optional.

## Environment variables
Set these in the Clever Cloud application console. Never commit real credentials:
- `DB_HOST`
- `DB_PORT` (3306)
- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`
- `SECRET_KEY` (long random value)

Rotate any database password previously pasted into a chat or committed to a repository.

## Run locally
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

## Deploy from GitHub with Clever Cloud
This is a Flask server application, not a GitHub Pages static site. In Clever Cloud, create a **Python** application from the GitHub repository `tharsan7708/savesphere` and select the `main` branch. The GitHub integration can deploy each push to that branch.

Set `CC_PYTHON_MODULE=app:app` and configure the database variables above. Configure a long random `SECRET_KEY`. Then check the Clever Cloud deployment logs.

Official guides:
- [Clever Cloud Python runtime](https://www.clever.cloud/developers/doc/deploy/applications/python)
- [Deploy from GitHub](https://www.clever.cloud/developers/doc/tools/github/)

## Important
- GitHub Pages cannot run Flask or connect securely to MySQL. The GitHub repository is the source code; Clever Cloud runs the Flask application and connects to MySQL.
- Never put database credentials or secret keys in frontend JavaScript or committed files.
