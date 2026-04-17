from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import datetime
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./portfolio.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Holding(Base):
    __tablename__ = "holdings"

    id = Column(Integer, primary_key=True, index=True)
    broker = Column(String, nullable=False)          # "Schwab", "Fidelity", "Robinhood", "Manual"
    account_type = Column(String, nullable=False)     # "Brokerage", "401K", "IRA", etc.
    ticker = Column(String, nullable=False, index=True)
    name = Column(String, nullable=True)
    shares = Column(Float, nullable=False)
    cost_basis_total = Column(Float, nullable=True)   # total $ invested
    cost_basis_per_share = Column(Float, nullable=True)
    cost_basis_method = Column(String, default="exact")  # exact | fifo | average | manual
    last_updated = Column(DateTime, default=datetime.datetime.utcnow)


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    broker = Column(String)
    account_type = Column(String)
    ticker = Column(String, index=True)
    transaction_type = Column(String)   # BUY | SELL | DIVIDEND | SPLIT
    shares = Column(Float)
    price_per_share = Column(Float, nullable=True)
    total_amount = Column(Float, nullable=True)
    date = Column(DateTime)
    description = Column(String, nullable=True)


class PriceCache(Base):
    __tablename__ = "price_cache"

    id = Column(Integer, primary_key=True, index=True)
    ticker = Column(String, index=True)
    cache_key = Column(String)          # "current" | "1d" | "7d" | "ytd" | "1y" | "5y" | "chart_*"
    data = Column(Text)                 # JSON blob
    cached_at = Column(DateTime, default=datetime.datetime.utcnow)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables():
    Base.metadata.create_all(bind=engine)
