"""
SQLAlchemy models for the data catalog.
"""
from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

EMBEDDING_DIM = 384  # all-MiniLM-L6-v2

from catalog.db import Base


class DomainProduct(Base):
    __tablename__ = "domain_product"
    __table_args__ = (UniqueConstraint("name"),)

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(Text)
    embeddings = Column(Vector(EMBEDDING_DIM))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    services = relationship("Service", back_populates="domain")


class Service(Base):
    __tablename__ = "service"
    __table_args__ = (UniqueConstraint("name", "domain_id"),)

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    domain_id = Column(Integer, ForeignKey("domain_product.id"), nullable=False)
    description = Column(Text)
    embeddings = Column(Vector(EMBEDDING_DIM))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    domain = relationship("DomainProduct", back_populates="services")
    db_schemas = relationship("DbSchema", back_populates="service")


class DbSchema(Base):
    __tablename__ = "db_schemas"
    __table_args__ = (UniqueConstraint("instance_name", "service_id"),)

    id = Column(Integer, primary_key=True)
    instance_name = Column(String, nullable=False)
    domain = Column(String)
    service_id = Column(Integer, ForeignKey("service.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    service = relationship("Service", back_populates="db_schemas")
    db_tables = relationship("DbTable", back_populates="db_schema")


class DbTable(Base):
    __tablename__ = "db_tables"
    __table_args__ = (UniqueConstraint("db_schemas_id", "table"),)

    id = Column(Integer, primary_key=True)
    db_schemas_id = Column(Integer, ForeignKey("db_schemas.id"), nullable=False)
    table = Column(String, nullable=False)
    old_columns = Column(JSON)
    current_columns = Column(JSON)
    ingest_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    db_schema = relationship("DbSchema", back_populates="db_tables")
