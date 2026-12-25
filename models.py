
from sqlalchemy import Column, Integer, String, Float, JSON

from database import Base


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    price = Column(Integer, nullable=False)
    category = Column(String(50), nullable=False)


class PredictionHistory(Base):
    __tablename__ = "prediction_history"

    key = Column(String(512), primary_key=True)
    access_count = Column(Integer, nullable=False, default=0)
    first_access = Column(Float, nullable=False)
    last_access = Column(Float, nullable=False)
    access_timestamps = Column(JSON, nullable=False, default=list)
