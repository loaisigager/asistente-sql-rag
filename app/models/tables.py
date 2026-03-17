from sqlalchemy import Column, Integer, String, Float, Date, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from .base import Base


class Ventas(Base):
    __tablename__ = "ventas"

    id = Column(Integer, primary_key=True)
    fecha = Column(Date)
    total = Column(Float)
    
    detalles = relationship("DetalleVenta", back_populates="venta")


class DetalleVenta(Base):
    __tablename__ = "detalle_venta"

    id = Column(Integer, primary_key=True)
    venta_id = Column(Integer, ForeignKey("ventas.id"))
    producto_id = Column(Integer, ForeignKey("products.producto_id"))
    cantidad = Column(Float)
    precio_unitario = Column(Float)
    
    venta = relationship("Ventas", back_populates="detalles")
    producto = relationship("Products", back_populates="detalles")


class Products(Base):
    __tablename__ = "products"

    producto_id = Column(Integer, primary_key=True)
    nombre = Column(String)
    categoria_id = Column(Integer, ForeignKey("categorias.id"))
    
    categoria = relationship("Categorias", back_populates="productos")
    detalles = relationship("DetalleVenta", back_populates="producto")
    inventarios = relationship("Inventories", back_populates="producto")


class Categorias(Base):
    __tablename__ = "categorias"

    id = Column(Integer, primary_key=True)
    nombre = Column(String)
    
    productos = relationship("Products", back_populates="categoria")
    inventarios = relationship("Inventories", back_populates="categoria")


class Inventories(Base):
    __tablename__ = "inventories"

    id = Column(Integer, primary_key=True)
    producto_id = Column(Integer, ForeignKey("products.producto_id"))
    categoria_id = Column(Integer, ForeignKey("categorias.id"))
    proveedores = Column(String)
    existencia = Column(Float)
    costo_compra = Column(Float)
    cantidad_libras = Column(Float)
    cantidad_paquetes = Column(Float)
    cantidad_unidades = Column(Float)
    
    producto = relationship("Products", back_populates="inventarios")
    categoria = relationship("Categorias", back_populates="inventarios")
