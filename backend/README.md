# Backend - FastAPI Server

This is the FastAPI backend for the Expense Checker application.

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Configure `.env` file with your PostgreSQL database URL and JWT secret.

3. Run the server:
```bash
python main.py
```

Or with auto-reload during development:
```bash
uvicorn main:app --reload
```

The server will run on `http://localhost:3000` by default.

## API Endpoints

### Authentication
- `POST /api/register` - Register new user
- `POST /api/login` - Login and get JWT token

### Expenses
- `GET /api/expenses/history` - Get expense history (paginated)
- `POST /api/expenses` - Create new expense
- `PUT /api/expenses/{id}` - Update expense
- `DELETE /api/expenses/{id}` - Delete expense
- `GET /api/expenses/export` - Export expenses by date range
- `GET /api/expenses/meta` - Get metadata (earliest date)

### People
- `POST /api/people` - Add person
- `DELETE /api/people/{name}` - Delete person

### Categories
- `POST /api/categories` - Add category
- `DELETE /api/categories/{name}` - Delete category

### Data
- `GET /api/init` - Get user's people and categories

## Requirements
- Python 3.8+
- PostgreSQL database
