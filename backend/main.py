from fastapi import FastAPI, Depends, HTTPException, status, Query, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from datetime import datetime, timedelta
import bcrypt
import jwt
import os
from dotenv import load_dotenv

load_dotenv()

# Configuration
DATABASE_URL = os.getenv("DATABASE_URL")
JWT_SECRET = os.getenv("JWT_SECRET", "super_secret_key_change_this")
PORT = int(os.getenv("PORT", 3000))

# Database setup
engine = create_engine(DATABASE_URL, connect_args={"sslmode": "require"} if "postgresql" in DATABASE_URL else {})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# FastAPI app
app = FastAPI()

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Prefix
API_PREFIX = "/api"

# ============ DATABASE MODELS ============

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, index=True)
    password_hash = Column(String)

class Person(Base):
    __tablename__ = "people"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    name = Column(String)

class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    name = Column(String)

class Expense(Base):
    __tablename__ = "expenses"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    amount = Column(Float)
    person = Column(String)
    category = Column(String)
    description = Column(String)
    date = Column(DateTime)

Base.metadata.create_all(bind=engine)

# ============ PYDANTIC MODELS ============

class UserCreate(BaseModel):
    username: str
    password: str

class UserLogin(BaseModel):
    username: str
    password: str

class ExpenseCreate(BaseModel):
    amount: float
    person: str
    category: str
    description: str
    date: datetime

class ExpenseUpdate(BaseModel):
    amount: float
    person: str
    category: str
    description: str
    date: datetime

class PersonCreate(BaseModel):
    name: str

class CategoryCreate(BaseModel):
    name: str

# ============ DEPENDENCY FUNCTIONS ============

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(authorization: str = Header(None), db: Session = Depends(get_db)):
    if not authorization:
        raise HTTPException(status_code=401, detail="Access denied")

    try:
        scheme, token = authorization.split(" ")
        if scheme.lower() != "bearer":
            raise HTTPException(status_code=401, detail="Access denied")
    except (ValueError, AttributeError):
        raise HTTPException(status_code=401, detail="Access denied")

    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user_id: int = payload.get("id")
        if user_id is None:
            raise HTTPException(status_code=403, detail="Invalid token")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=403, detail="Invalid token")

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=403, detail="Invalid token")

    return user

# ============ AUTH ROUTES ============

@app.post(f"{API_PREFIX}/register")
async def register(user: UserCreate, db: Session = Depends(get_db)):
    if not user.username or not user.password:
        raise HTTPException(status_code=400, detail="Missing fields")

    existing_user = db.query(User).filter(User.username == user.username).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Username already exists")

    hashed_password = bcrypt.hashpw(user.password.encode(), bcrypt.gensalt(10)).decode()

    new_user = User(username=user.username, password_hash=hashed_password)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    user_id = new_user.id

    # Create default categories and people
    default_cats = ['Lunch', 'Dinner', 'Travel', 'Bills', 'Snacks']
    for cat in default_cats:
        existing_cat = db.query(Category).filter(
            Category.user_id == user_id,
            Category.name == cat
        ).first()
        if not existing_cat:
            db.add(Category(user_id=user_id, name=cat))

    existing_me = db.query(Person).filter(
        Person.user_id == user_id,
        Person.name == 'Me'
    ).first()
    if not existing_me:
        db.add(Person(user_id=user_id, name='Me'))

    db.commit()
    return {"status": "success", "message": "User created"}

@app.post(f"{API_PREFIX}/login")
async def login(user: UserLogin, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.username == user.username).first()
    if not db_user:
        raise HTTPException(status_code=400, detail="User not found")

    if not bcrypt.checkpw(user.password.encode(), db_user.password_hash.encode()):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = jwt.encode(
        {
            "id": db_user.id,
            "username": db_user.username,
            "exp": datetime.utcnow() + timedelta(days=30)
        },
        JWT_SECRET,
        algorithm="HS256"
    )

    return {"status": "success", "token": token, "username": db_user.username}

# ============ DATA ROUTES ============

@app.get(f"{API_PREFIX}/init")
async def init(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    people = db.query(Person).filter(Person.user_id == current_user.id).order_by(Person.id).all()
    categories = db.query(Category).filter(Category.user_id == current_user.id).order_by(Category.id).all()

    return {
        "status": "success",
        "people": [p.name for p in people],
        "categories": [c.name for c in categories]
    }

@app.post(f"{API_PREFIX}/expenses")
async def create_expense(
    expense: ExpenseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    new_expense = Expense(
        user_id=current_user.id,
        amount=expense.amount,
        person=expense.person,
        category=expense.category,
        description=expense.description,
        date=expense.date
    )
    db.add(new_expense)
    db.commit()
    return {"status": "success", "message": "Saved successfully"}

@app.get(f"{API_PREFIX}/expenses/history")
async def get_history(
    page: int = Query(0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    limit = 10
    offset = page * limit

    expenses = db.query(Expense).filter(
        Expense.user_id == current_user.id
    ).order_by(Expense.date.desc()).offset(offset).limit(limit).all()

    return {
        "status": "success",
        "transactions": [
            {
                "id": e.id,
                "amount": e.amount,
                "person": e.person,
                "category": e.category,
                "description": e.description,
                "date": e.date.isoformat()
            }
            for e in expenses
        ]
    }

@app.get(f"{API_PREFIX}/expenses/meta")
async def get_meta(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    from sqlalchemy import func
    result = db.query(func.min(Expense.date)).filter(Expense.user_id == current_user.id).scalar()

    return {"status": "success", "firstDate": result.isoformat() if result else None}

@app.get(f"{API_PREFIX}/expenses/export")
async def export_expenses(
    startDate: str = Query(None),
    endDate: str = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Expense).filter(Expense.user_id == current_user.id)

    if startDate and endDate:
        start = datetime.fromisoformat(startDate)
        end = datetime.fromisoformat(endDate)
        query = query.filter(Expense.date >= start, Expense.date <= end)
    else:
        # Default: Last 30 days, limit 100
        query = query.filter(Expense.date >= datetime.utcnow() - timedelta(days=30))
        query = query.limit(100)

    expenses = query.order_by(Expense.date.desc()).all()

    return {
        "status": "success",
        "transactions": [
            {
                "id": e.id,
                "amount": e.amount,
                "person": e.person,
                "category": e.category,
                "description": e.description,
                "date": e.date.isoformat()
            }
            for e in expenses
        ]
    }

@app.put(f"{API_PREFIX}/expenses/{{expense_id}}")
async def update_expense(
    expense_id: int,
    expense: ExpenseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.user_id == current_user.id
    ).first()

    if not db_expense:
        raise HTTPException(status_code=404, detail="Expense not found")

    db_expense.amount = expense.amount
    db_expense.person = expense.person
    db_expense.category = expense.category
    db_expense.description = expense.description
    db_expense.date = expense.date

    db.commit()
    return {"status": "success", "message": "Updated successfully"}

@app.delete(f"{API_PREFIX}/expenses/{{expense_id}}")
async def delete_expense(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db_expense = db.query(Expense).filter(
        Expense.id == expense_id,
        Expense.user_id == current_user.id
    ).first()

    if not db_expense:
        raise HTTPException(status_code=404, detail="Expense not found")

    db.delete(db_expense)
    db.commit()
    return {"status": "success", "message": "Deleted successfully"}

@app.post(f"{API_PREFIX}/people")
async def create_person(
    person: PersonCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    existing = db.query(Person).filter(
        Person.user_id == current_user.id,
        Person.name == person.name
    ).first()

    if not existing:
        db.add(Person(user_id=current_user.id, name=person.name))
        db.commit()

    return {"status": "success"}

@app.post(f"{API_PREFIX}/categories")
async def create_category(
    category: CategoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    existing = db.query(Category).filter(
        Category.user_id == current_user.id,
        Category.name == category.name
    ).first()

    if not existing:
        db.add(Category(user_id=current_user.id, name=category.name))
        db.commit()

    return {"status": "success"}

@app.delete(f"{API_PREFIX}/categories/{{name}}")
async def delete_category(
    name: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    from urllib.parse import unquote
    decoded_name = unquote(name)

    db.query(Category).filter(
        Category.user_id == current_user.id,
        Category.name == decoded_name
    ).delete()
    db.commit()

    return {"status": "success"}

@app.delete(f"{API_PREFIX}/people/{{name}}")
async def delete_person(
    name: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    from urllib.parse import unquote
    decoded_name = unquote(name)

    if decoded_name == 'Me':
        raise HTTPException(status_code=403, detail="Cannot delete default profile")

    db.query(Person).filter(
        Person.user_id == current_user.id,
        Person.name == decoded_name
    ).delete()
    db.commit()

    return {"status": "success"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=PORT)
