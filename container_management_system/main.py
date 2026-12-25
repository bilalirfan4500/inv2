from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Annotated, Any, Literal

import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    func,
    or_,
    text,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./nlc_odt.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
passwords = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)
JWT_SECRET = os.getenv("SECRET_KEY", "")
JWT_ALGORITHM = "HS256"
TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(40), default="Operations Staff")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ShippingLine(Base):
    __tablename__ = "shipping_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    containers: Mapped[list[Container]] = relationship(back_populates="shipping_line")


class Warehouse(Base):
    __tablename__ = "warehouses"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    location: Mapped[str] = mapped_column(String(255), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Container(Base):
    __tablename__ = "containers"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(20), index=True)
    size: Mapped[str] = mapped_column(String(20))
    shipping_line_id: Mapped[int] = mapped_column(ForeignKey("shipping_lines.id"))
    vessel: Mapped[str] = mapped_column(String(160), default="")
    voyage: Mapped[str] = mapped_column(String(100), default="")
    bill_of_lading: Mapped[str] = mapped_column(String(120), default="")
    arrival_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    gate_in: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    transporter: Mapped[str] = mapped_column(String(160), default="")
    truck_number: Mapped[str] = mapped_column(String(50), default="")
    seal_number: Mapped[str] = mapped_column(String(80), default="")
    remarks: Mapped[str] = mapped_column(Text, default="")
    loaded: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(30), default="Inside", index=True)
    shipping_line: Mapped[ShippingLine] = relationship(back_populates="containers")
    gate_outs: Mapped[list[GateOut]] = relationship(back_populates="container", order_by="GateOut.gate_out")
    destuffings: Mapped[list[Destuffing]] = relationship(back_populates="container")
    cargo: Mapped[list[CargoItem]] = relationship(back_populates="container")


Index(
    "uq_containers_active_number",
    Container.number,
    unique=True,
    postgresql_where=text("status != 'Dispatched'"),
    sqlite_where=text("status != 'Dispatched'"),
)


class GateOut(Base):
    __tablename__ = "gate_outs"
    id: Mapped[int] = mapped_column(primary_key=True)
    container_id: Mapped[int] = mapped_column(ForeignKey("containers.id"), index=True)
    gate_out: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    truck_number: Mapped[str] = mapped_column(String(50), default="")
    transporter: Mapped[str] = mapped_column(String(160), default="")
    dispatch_reference: Mapped[str] = mapped_column(String(100), default="")
    destination: Mapped[str] = mapped_column(String(180), default="")
    remarks: Mapped[str] = mapped_column(Text, default="")
    container: Mapped[Container] = relationship(back_populates="gate_outs")


class Destuffing(Base):
    __tablename__ = "destuffings"
    id: Mapped[int] = mapped_column(primary_key=True)
    container_id: Mapped[int] = mapped_column(ForeignKey("containers.id"), index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    warehouse_id: Mapped[int | None] = mapped_column(ForeignKey("warehouses.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="Pending", index=True)
    remarks: Mapped[str] = mapped_column(Text, default="")
    container: Mapped[Container] = relationship(back_populates="destuffings")
    items: Mapped[list[CargoItem]] = relationship(back_populates="destuffing")


class CargoItem(Base):
    __tablename__ = "cargo_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    destuffing_id: Mapped[int] = mapped_column(ForeignKey("destuffings.id"), index=True)
    container_id: Mapped[int] = mapped_column(ForeignKey("containers.id"), index=True)
    item_name: Mapped[str] = mapped_column(String(180), index=True)
    item_code: Mapped[str] = mapped_column(String(80), default="", index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(100), default="")
    package_type: Mapped[str] = mapped_column(String(80), default="")
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    damaged_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    unit: Mapped[str] = mapped_column(String(40), default="pcs")
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    rack: Mapped[str] = mapped_column(String(40), default="")
    shelf: Mapped[str] = mapped_column(String(40), default="")
    row: Mapped[str] = mapped_column(String(40), default="")
    pallet: Mapped[str] = mapped_column(String(40), default="")
    destuffing: Mapped[Destuffing] = relationship(back_populates="items")
    container: Mapped[Container] = relationship(back_populates="cargo")


class InventoryStock(Base):
    __tablename__ = "inventory_stocks"
    __table_args__ = (
        UniqueConstraint("item_code", "warehouse_id", "rack", "shelf", "row", "pallet", "container_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    item_name: Mapped[str] = mapped_column(String(180), index=True)
    item_code: Mapped[str] = mapped_column(String(80), default="", index=True)
    category: Mapped[str] = mapped_column(String(100), default="")
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    container_id: Mapped[int | None] = mapped_column(ForeignKey("containers.id"), nullable=True, index=True)
    rack: Mapped[str] = mapped_column(String(40), default="")
    shelf: Mapped[str] = mapped_column(String(40), default="")
    row: Mapped[str] = mapped_column(String(40), default="")
    pallet: Mapped[str] = mapped_column(String(40), default="")
    unit: Mapped[str] = mapped_column(String(40), default="pcs")
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)
    damaged_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), default=0)


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("inventory_stocks.id"), index=True)
    transaction_type: Mapped[str] = mapped_column(String(30))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    balance_after: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    reference: Mapped[str] = mapped_column(String(120), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


class Reconciliation(Base):
    __tablename__ = "reconciliations"
    id: Mapped[int] = mapped_column(primary_key=True)
    stock_id: Mapped[int] = mapped_column(ForeignKey("inventory_stocks.id"), index=True)
    reconciliation_date: Mapped[date] = mapped_column(Date, default=date.today)
    system_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    physical_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    difference: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    reason: Mapped[str] = mapped_column(Text, default="")
    remarks: Mapped[str] = mapped_column(Text, default="")
    verified_by: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(30), default="Pending Verification")
    approved_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class LoginInput(BaseModel):
    username: str
    password: str


class UserInput(BaseModel):
    username: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    role: Literal["Admin", "Operations Staff", "Warehouse Staff", "Management / Reporting"]


class ShippingLineInput(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    code: str = Field(min_length=2, max_length=40)
    contact: str = ""
    active: bool = True


class WarehouseInput(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    code: str = Field(min_length=2, max_length=40)
    location: str = ""
    active: bool = True


class ContainerInput(BaseModel):
    number: str = Field(min_length=4, max_length=20)
    size: Literal["20ft", "40ft", "Other"]
    shipping_line_id: int
    vessel: str = ""
    voyage: str = ""
    bill_of_lading: str = ""
    arrival_date: date | None = None
    gate_in: datetime | None = None
    transporter: str = ""
    truck_number: str = ""
    seal_number: str = ""
    remarks: str = ""
    loaded: bool = True


class GateOutInput(BaseModel):
    gate_out: datetime | None = None
    truck_number: str = ""
    transporter: str = ""
    dispatch_reference: str = ""
    destination: str = ""
    remarks: str = ""


class CargoInput(BaseModel):
    item_name: str = Field(min_length=1, max_length=180)
    item_code: str = ""
    description: str = ""
    category: str = ""
    package_type: str = ""
    quantity: Decimal = Field(gt=0)
    damaged_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    unit: str = "pcs"
    warehouse_id: int
    rack: str = ""
    shelf: str = ""
    row: str = ""
    pallet: str = ""

    @model_validator(mode="after")
    def damage_cannot_exceed_quantity(self) -> CargoInput:
        if self.damaged_quantity > self.quantity:
            raise ValueError("Damaged quantity cannot exceed total quantity")
        return self


class DestuffInput(BaseModel):
    container_id: int
    warehouse_id: int | None = None
    status: str = "Pending"
    started_at: datetime | None = None
    completed_at: datetime | None = None
    remarks: str = ""
    items: list[CargoInput] = Field(default_factory=list)


class StockMovementInput(BaseModel):
    stock_id: int
    quantity: Decimal = Field(gt=0)
    note: str = ""
    reference: str = ""


class ReconciliationInput(BaseModel):
    stock_id: int
    physical_quantity: Decimal = Field(ge=0)
    reason: str = ""
    remarks: str = ""
    verified_by: str = ""


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_token(user: User) -> str:
    if not JWT_SECRET:
        raise HTTPException(status_code=500, detail="SECRET_KEY must be configured")
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user.id), "role": user.role, "iat": now, "exp": now + timedelta(minutes=TOKEN_MINUTES)},
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None or not JWT_SECRET:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token") from None
    user = db.get(User, user_id)
    if user is None or not user.active:
        raise HTTPException(status_code=401, detail="User is inactive or no longer exists")
    return user


def roles(*allowed: str):
    def check(user: Annotated[User, Depends(current_user)]) -> User:
        if user.role != "Admin" and user.role not in allowed:
            raise HTTPException(status_code=403, detail="You do not have permission to perform this action")
        return user
    return check


def container_data(item: Container) -> dict[str, Any]:
    return {
        "id": item.id, "number": item.number, "size": item.size,
        "shipping_line_id": item.shipping_line_id,
        "shipping_line": item.shipping_line.name if item.shipping_line else "",
        "vessel": item.vessel, "voyage": item.voyage, "bill_of_lading": item.bill_of_lading,
        "arrival_date": item.arrival_date, "gate_in": item.gate_in, "transporter": item.transporter,
        "truck_number": item.truck_number, "seal_number": item.seal_number, "remarks": item.remarks,
        "loaded": item.loaded, "status": item.status,
    }


def stock_data(db: Session, stock: InventoryStock) -> dict[str, Any]:
    warehouse = db.get(Warehouse, stock.warehouse_id)
    container = db.get(Container, stock.container_id) if stock.container_id else None
    return {
        "id": stock.id, "item_name": stock.item_name, "item_code": stock.item_code,
        "category": stock.category, "warehouse_id": stock.warehouse_id,
        "warehouse": warehouse.name if warehouse else "", "container_id": stock.container_id,
        "container_number": container.number if container else "", "rack": stock.rack,
        "shelf": stock.shelf, "row": stock.row, "pallet": stock.pallet,
        "unit": stock.unit, "quantity": stock.quantity, "damaged_quantity": stock.damaged_quantity,
        "available_quantity": stock.quantity - stock.damaged_quantity,
    }


def write_transaction(
    db: Session, stock: InventoryStock, transaction_type: str, quantity: Decimal,
    reference: str, note: str, username: str,
) -> None:
    db.add(InventoryTransaction(
        stock_id=stock.id, transaction_type=transaction_type, quantity=quantity,
        balance_after=stock.quantity, reference=reference, note=note, created_by=username,
    ))


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    admin_username = os.getenv("INITIAL_ADMIN_USERNAME")
    admin_password = os.getenv("INITIAL_ADMIN_PASSWORD")
    admin_email = os.getenv("INITIAL_ADMIN_EMAIL")
    if admin_username and admin_password and admin_email:
        with SessionLocal() as db:
            if db.query(User).filter(or_(User.username == admin_username, User.email == admin_email)).first() is None:
                db.add(User(
                    username=admin_username, email=admin_email,
                    password_hash=passwords.hash(admin_password), role="Admin",
                ))
                db.commit()
    yield


app = FastAPI(title="NLC ODT Operations", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/login")
def login(data: LoginInput, db: Annotated[Session, Depends(get_db)]):
    user = db.query(User).filter(or_(User.username == data.username, User.email == data.username)).first()
    if user is None or not user.active or not passwords.verify(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    return {
        "access_token": create_token(user), "token_type": "bearer",
        "user": {"id": user.id, "username": user.username, "email": user.email, "role": user.role},
    }


@app.get("/api/auth/me")
def me(user: Annotated[User, Depends(current_user)]):
    return {"id": user.id, "username": user.username, "email": user.email, "role": user.role}


@app.post("/api/auth/users", status_code=201)
def create_user(
    data: UserInput, db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Admin"))],
):
    values = data.model_dump()
    if db.query(User).filter(or_(User.username == values["username"], User.email == values["email"])).first():
        raise HTTPException(status_code=409, detail="Username or email is already in use")
    user = User(
        username=values["username"], email=values["email"],
        password_hash=passwords.hash(values["password"]), role=values["role"],
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Username or email is already in use") from exc
    return {"id": user.id, "username": user.username, "email": user.email, "role": user.role}


@app.get("/api/auth/users")
def list_users(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Admin"))],
):
    return [
        {"id": user.id, "username": user.username, "email": user.email, "role": user.role, "active": user.active}
        for user in db.query(User).order_by(User.username).all()
    ]


@app.get("/api/shipping-lines")
def list_shipping_lines(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
):
    return [
        {"id": item.id, "name": item.name, "code": item.code, "contact": item.contact, "active": item.active,
         "container_count": db.query(Container).filter(Container.shipping_line_id == item.id).count()}
        for item in db.query(ShippingLine).order_by(ShippingLine.name).all()
    ]


@app.post("/api/shipping-lines", status_code=201)
def add_shipping_line(
    data: ShippingLineInput, db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Operations Staff"))],
):
    item = ShippingLine(**data.model_dump())
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Shipping line name or code already exists") from exc
    db.refresh(item)
    return {"id": item.id, **data.model_dump()}


@app.put("/api/shipping-lines/{line_id}")
def update_shipping_line(
    line_id: int, data: ShippingLineInput, db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Operations Staff"))],
):
    item = db.get(ShippingLine, line_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Shipping line not found")
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Shipping line name or code already exists") from exc
    return {"id": item.id, **data.model_dump()}


@app.delete("/api/shipping-lines/{line_id}", status_code=204)
def delete_shipping_line(
    line_id: int, db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Operations Staff"))],
):
    item = db.get(ShippingLine, line_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Shipping line not found")
    if db.query(Container).filter(Container.shipping_line_id == item.id).first():
        raise HTTPException(status_code=409, detail="This line has associated containers; deactivate it instead")
    db.delete(item)
    db.commit()


@app.get("/api/warehouses")
def list_warehouses(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)]):
    return [
        {"id": item.id, "name": item.name, "code": item.code, "location": item.location, "active": item.active}
        for item in db.query(Warehouse).order_by(Warehouse.name).all()
    ]


@app.post("/api/warehouses", status_code=201)
def add_warehouse(
    data: WarehouseInput, db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Warehouse Staff"))],
):
    item = Warehouse(**data.model_dump())
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Warehouse name or code already exists") from exc
    db.refresh(item)
    return {"id": item.id, **data.model_dump()}


@app.get("/api/containers")
def list_containers(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
    search: str = "", status_filter: str = "", shipping_line_id: int | None = None,
    page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
):
    query = db.query(Container)
    if search:
        query = query.filter(or_(Container.number.ilike(f"%{search}%"), Container.vessel.ilike(f"%{search}%")))
    if status_filter:
        query = query.filter(Container.status == status_filter)
    if shipping_line_id:
        query = query.filter(Container.shipping_line_id == shipping_line_id)
    total = query.count()
    rows = query.order_by(Container.gate_in.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [container_data(row) for row in rows], "total": total, "page": page, "page_size": page_size}


@app.get("/api/containers/export.xlsx")
def export_containers_excel(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Container register"
    columns = [
        "Container number", "Size", "Shipping line", "Vessel", "Voyage",
        "Bill of lading", "Arrival date", "Gate-in", "Transporter", "Truck",
        "Seal", "Status", "Loaded",
    ]
    sheet.append(columns)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(fill_type="solid", fgColor="102B46")
    rows = db.query(Container).order_by(Container.gate_in.desc()).all()
    for item in rows:
        sheet.append([
            item.number, item.size, item.shipping_line.name, item.vessel, item.voyage,
            item.bill_of_lading, item.arrival_date, item.gate_in, item.transporter,
            item.truck_number, item.seal_number, item.status, "Loaded" if item.loaded else "Empty",
        ])
    for column in sheet.columns:
        sheet.column_dimensions[column[0].column_letter].width = min(
            max(max(len(str(cell.value or "")) for cell in column) + 2, 12), 32,
        )
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="container-register.xlsx"'},
    )


@app.post("/api/containers", status_code=201)
def add_container(
    data: ContainerInput, db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Operations Staff"))],
):
    number = data.number.upper().replace(" ", "")
    if data.size not in {"20ft", "40ft", "Other"}:
        raise HTTPException(status_code=422, detail="Size must be 20ft, 40ft or Other")
    if db.query(Container).filter(Container.number == number, Container.status != "Dispatched").first():
        raise HTTPException(status_code=409, detail="An active registration already exists for this container")
    if db.get(ShippingLine, data.shipping_line_id) is None:
        raise HTTPException(status_code=404, detail="Shipping line not found")
    payload = data.model_dump(exclude={"gate_in", "number"})
    item = Container(**payload, number=number, gate_in=data.gate_in or datetime.now(timezone.utc), status="Inside")
    db.add(item)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An active registration already exists for this container") from exc
    db.refresh(item)
    return container_data(item)


@app.put("/api/containers/{container_id}")
def update_container(
    container_id: int, data: ContainerInput, db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Operations Staff"))],
):
    item = db.get(Container, container_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Container not found")
    if item.status == "Dispatched":
        raise HTTPException(status_code=409, detail="Dispatched container registration cannot be edited")
    number = data.number.upper().replace(" ", "")
    if db.query(Container).filter(Container.number == number, Container.id != item.id, Container.status != "Dispatched").first():
        raise HTTPException(status_code=409, detail="An active registration already exists for this container")
    for key, value in data.model_dump(exclude={"gate_in"}).items():
        setattr(item, key, value)
    item.number = number
    if data.gate_in:
        item.gate_in = data.gate_in
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An active registration already exists for this container") from exc
    return container_data(item)


@app.post("/api/containers/{container_id}/gate-out", status_code=201)
def gate_out_container(
    container_id: int, data: GateOutInput, db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Operations Staff"))],
):
    item = db.query(Container).filter(Container.id == container_id).with_for_update().first()
    if item is None:
        raise HTTPException(status_code=404, detail="Container not found")
    if item.status != "Inside":
        raise HTTPException(status_code=409, detail="Only a container currently inside the terminal can be dispatched")
    event = GateOut(container_id=item.id, **data.model_dump(exclude={"gate_out"}), gate_out=data.gate_out or datetime.now(timezone.utc))
    item.status = "Dispatched"
    db.add(event)
    db.commit()
    return {"id": event.id, "container": item.number, "status": item.status, "gate_out": event.gate_out}


@app.get("/api/containers/{container_id}/history")
def container_history(
    container_id: int, db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(current_user)],
):
    item = db.get(Container, container_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Container not found")
    timeline = [{
        "type": "Gate In", "date": item.gate_in, "description": f"Arrived via {item.truck_number or 'truck not recorded'}",
    }]
    for record in item.destuffings:
        timeline.append({"type": f"Destuffing · {record.status}", "date": record.started_at or record.completed_at, "description": record.remarks or "Destuffing activity"})
        for cargo in record.items:
            warehouse = db.get(Warehouse, cargo.warehouse_id)
            timeline.append({"type": "Cargo received", "date": record.started_at, "description": f"{cargo.item_name}: {cargo.quantity} {cargo.unit} · {warehouse.name if warehouse else 'Warehouse unavailable'}"})
    for event in item.gate_outs:
        timeline.append({"type": "Gate Out", "date": event.gate_out, "description": f"Dispatched to {event.destination or 'destination not recorded'}"})
    def timeline_key(event: dict[str, Any]) -> datetime:
        value = event["date"]
        if value is None:
            return datetime.min.replace(tzinfo=timezone.utc)
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    return {"container": container_data(item), "timeline": sorted(timeline, key=timeline_key)}


@app.get("/api/destuffing")
def list_destuffing(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
):
    rows = db.query(Destuffing).order_by(Destuffing.id.desc()).limit(250).all()
    return [
        {"id": row.id, "container_id": row.container_id, "container": row.container.number,
         "status": row.status, "started_at": row.started_at, "completed_at": row.completed_at,
         "warehouse_id": row.warehouse_id, "items": len(row.items), "remarks": row.remarks}
        for row in rows
    ]


@app.post("/api/destuffing", status_code=201)
def add_destuffing(
    data: DestuffInput, db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(roles("Operations Staff", "Warehouse Staff"))],
):
    container = db.get(Container, data.container_id)
    if container is None:
        raise HTTPException(status_code=404, detail="Container not found")
    if container.status != "Inside":
        raise HTTPException(status_code=409, detail="Destuffing can only be recorded for containers inside the terminal")
    if data.status not in {"Pending", "In Progress", "Completed"}:
        raise HTTPException(status_code=422, detail="Invalid destuffing status")
    now = datetime.now(timezone.utc)
    job = Destuffing(
        container_id=container.id, warehouse_id=data.warehouse_id, status=data.status,
        remarks=data.remarks,
        started_at=data.started_at or (now if data.status != "Pending" else None),
        completed_at=data.completed_at or (now if data.status == "Completed" else None),
    )
    db.add(job)
    db.flush()
    for cargo in data.items:
        if db.get(Warehouse, cargo.warehouse_id) is None:
            db.rollback()
            raise HTTPException(status_code=404, detail=f"Warehouse {cargo.warehouse_id} not found")
        item_code = cargo.item_code or cargo.item_name.strip().upper().replace(" ", "-")[:80]
        detail = CargoItem(
            destuffing_id=job.id, container_id=container.id, item_name=cargo.item_name,
            item_code=item_code, description=cargo.description, category=cargo.category,
            package_type=cargo.package_type, quantity=cargo.quantity,
            damaged_quantity=cargo.damaged_quantity, unit=cargo.unit, warehouse_id=cargo.warehouse_id,
            rack=cargo.rack, shelf=cargo.shelf, row=cargo.row, pallet=cargo.pallet,
        )
        db.add(detail)
        stock = db.query(InventoryStock).filter_by(
            item_code=item_code, warehouse_id=cargo.warehouse_id, rack=cargo.rack,
            shelf=cargo.shelf, row=cargo.row, pallet=cargo.pallet, container_id=container.id,
        ).first()
        if stock is None:
            stock = InventoryStock(
                item_name=cargo.item_name, item_code=item_code, category=cargo.category,
                warehouse_id=cargo.warehouse_id, container_id=container.id, rack=cargo.rack,
                shelf=cargo.shelf, row=cargo.row, pallet=cargo.pallet, unit=cargo.unit,
                quantity=Decimal("0"), damaged_quantity=Decimal("0"),
            )
            db.add(stock)
            db.flush()
        stock.quantity += cargo.quantity
        stock.damaged_quantity += cargo.damaged_quantity
        write_transaction(db, stock, "Stock In", cargo.quantity, f"DEST-{job.id}", f"Received from {container.number}", user.username)
    db.commit()
    return {"id": job.id, "container": container.number, "status": job.status, "cargo_items": len(data.items)}


@app.patch("/api/destuffing/{job_id}")
def update_destuffing(
    job_id: int, data: dict[str, str], db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(roles("Operations Staff", "Warehouse Staff"))],
):
    job = db.get(Destuffing, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Destuffing record not found")
    new_status = data.get("status", job.status)
    if new_status not in {"Pending", "In Progress", "Completed"}:
        raise HTTPException(status_code=422, detail="Invalid destuffing status")
    job.status = new_status
    if new_status in {"In Progress", "Completed"} and job.started_at is None:
        job.started_at = datetime.now(timezone.utc)
    if new_status == "Completed":
        job.completed_at = datetime.now(timezone.utc)
    if "remarks" in data:
        job.remarks = data["remarks"]
    db.commit()
    return {"id": job.id, "status": job.status, "completed_at": job.completed_at}


@app.get("/api/inventory")
def list_inventory(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
    search: str = "", warehouse_id: int | None = None, category: str = "",
):
    query = db.query(InventoryStock)
    if search:
        query = query.filter(or_(InventoryStock.item_name.ilike(f"%{search}%"), InventoryStock.item_code.ilike(f"%{search}%")))
    if warehouse_id:
        query = query.filter(InventoryStock.warehouse_id == warehouse_id)
    if category:
        query = query.filter(InventoryStock.category == category)
    return [stock_data(db, stock) for stock in query.order_by(InventoryStock.item_name).all()]


@app.get("/api/inventory/transactions")
def inventory_transactions(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
    stock_id: int | None = None,
):
    query = db.query(InventoryTransaction)
    if stock_id:
        query = query.filter(InventoryTransaction.stock_id == stock_id)
    return [
        {"id": tx.id, "stock_id": tx.stock_id, "item_name": db.get(InventoryStock, tx.stock_id).item_name,
         "type": tx.transaction_type, "quantity": tx.quantity, "balance_after": tx.balance_after,
         "reference": tx.reference, "note": tx.note, "created_by": tx.created_by, "created_at": tx.created_at}
        for tx in query.order_by(InventoryTransaction.created_at.desc()).limit(500).all()
    ]


def move_stock(
    data: StockMovementInput, direction: int, transaction_type: str,
    db: Session, user: User,
):
    stock = db.query(InventoryStock).filter(InventoryStock.id == data.stock_id).with_for_update().first()
    if stock is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    change = data.quantity * direction
    if stock.quantity + change < 0:
        raise HTTPException(status_code=409, detail="Stock-out quantity exceeds available inventory")
    stock.quantity += change
    if stock.damaged_quantity > stock.quantity:
        raise HTTPException(status_code=409, detail="Cannot remove stock that is marked damaged")
    write_transaction(db, stock, transaction_type, data.quantity, data.reference, data.note, user.username)
    db.commit()
    return stock_data(db, stock)


@app.post("/api/inventory/stock-in")
def stock_in(
    data: StockMovementInput, db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(roles("Warehouse Staff"))],
):
    return move_stock(data, 1, "Stock In", db, user)


@app.post("/api/inventory/stock-out")
def stock_out(
    data: StockMovementInput, db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(roles("Warehouse Staff"))],
):
    return move_stock(data, -1, "Stock Out", db, user)


@app.get("/api/reconciliations")
def list_reconciliations(db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)]):
    rows = db.query(Reconciliation).order_by(Reconciliation.created_at.desc()).limit(250).all()
    return [
        {"id": row.id, "stock_id": row.stock_id, "item_name": db.get(InventoryStock, row.stock_id).item_name,
         "reconciliation_date": row.reconciliation_date, "system_quantity": row.system_quantity,
         "physical_quantity": row.physical_quantity, "difference": row.difference, "reason": row.reason,
         "remarks": row.remarks, "verified_by": row.verified_by, "status": row.status,
         "approved_by": row.approved_by}
        for row in rows
    ]


@app.post("/api/reconciliations", status_code=201)
def add_reconciliation(
    data: ReconciliationInput, db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(roles("Warehouse Staff"))],
):
    stock = db.get(InventoryStock, data.stock_id)
    if stock is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    if data.physical_quantity < stock.damaged_quantity:
        raise HTTPException(status_code=409, detail="Physical quantity cannot be below the recorded damaged quantity")
    difference = data.physical_quantity - stock.quantity
    row = Reconciliation(
        stock_id=stock.id, system_quantity=stock.quantity, physical_quantity=data.physical_quantity,
        difference=difference, reason=data.reason, remarks=data.remarks,
        verified_by=data.verified_by or user.username,
        status="Pending Verification",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "difference": row.difference, "status": row.status}


@app.post("/api/reconciliations/{reconciliation_id}/approve")
def approve_reconciliation(
    reconciliation_id: int, db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(roles("Warehouse Staff"))],
):
    row = db.get(Reconciliation, reconciliation_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Reconciliation not found")
    if row.approved_by:
        raise HTTPException(status_code=409, detail="Reconciliation has already been approved")
    stock = db.query(InventoryStock).filter(InventoryStock.id == row.stock_id).with_for_update().first()
    if stock is None:
        raise HTTPException(status_code=404, detail="Inventory item not found")
    if stock.quantity != row.system_quantity:
        raise HTTPException(status_code=409, detail="Inventory changed after this count; create a new reconciliation")
    previous = stock.quantity
    stock.quantity = row.physical_quantity
    row.status = "Matched" if row.difference == 0 else ("Shortage" if row.difference < 0 else "Excess")
    row.approved_by = user.username
    if row.difference != 0:
        write_transaction(
            db, stock, "Adjustment", row.physical_quantity - previous,
            f"RECON-{row.id}", row.reason or "Approved stock reconciliation", user.username,
        )
    db.commit()
    return {"id": row.id, "status": row.status, "approved_by": row.approved_by}


@app.get("/api/dashboard")
def dashboard(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
    start_date: date | None = None, end_date: date | None = None,
):
    today = date.today()
    start = start_date or date(today.year, today.month, 1)
    end = end_date or today
    received = db.query(Container).filter(func.date(Container.gate_in) >= start, func.date(Container.gate_in) <= end)
    total_received = received.count()
    dispatched = db.query(GateOut).filter(func.date(GateOut.gate_out) >= start, func.date(GateOut.gate_out) <= end).count()
    inside = db.query(Container).filter(Container.status == "Inside").count()
    pending = db.query(Destuffing).filter(Destuffing.status == "Pending").count()
    completed = db.query(Destuffing).filter(Destuffing.status == "Completed").count()
    stocks = db.query(InventoryStock).all()
    cargo_quantity = sum((stock.quantity for stock in stocks), Decimal("0"))
    monthly = []
    inventory_monthly = []
    for offset in range(5, -1, -1):
        month_index = today.year * 12 + today.month - 1 - offset
        year, month = divmod(month_index, 12)
        month_start = date(year, month + 1, 1)
        next_index = month_index + 1
        next_year, next_month_number = divmod(next_index, 12)
        next_month = date(next_year, next_month_number + 1, 1)
        monthly.append({
            "month": month_start.strftime("%b"),
            "in": db.query(Container).filter(Container.gate_in >= month_start, Container.gate_in < next_month).count(),
            "out": db.query(GateOut).filter(GateOut.gate_out >= month_start, GateOut.gate_out < next_month).count(),
        })
        movement_start = datetime.combine(month_start, datetime.min.time(), tzinfo=timezone.utc)
        movement_end = datetime.combine(next_month, datetime.min.time(), tzinfo=timezone.utc)
        inventory_monthly.append({
            "month": month_start.strftime("%b"),
            "in": db.query(func.coalesce(func.sum(InventoryTransaction.quantity), 0)).filter(
                InventoryTransaction.transaction_type == "Stock In",
                InventoryTransaction.created_at >= movement_start,
                InventoryTransaction.created_at < movement_end,
            ).scalar(),
            "out": db.query(func.coalesce(func.sum(InventoryTransaction.quantity), 0)).filter(
                InventoryTransaction.transaction_type == "Stock Out",
                InventoryTransaction.created_at >= movement_start,
                InventoryTransaction.created_at < movement_end,
            ).scalar(),
            "adjustments": db.query(func.coalesce(func.sum(InventoryTransaction.quantity), 0)).filter(
                InventoryTransaction.transaction_type == "Adjustment",
                InventoryTransaction.created_at >= movement_start,
                InventoryTransaction.created_at < movement_end,
            ).scalar(),
        })
    by_line = [
        {"name": line.name, "count": db.query(Container).filter(Container.shipping_line_id == line.id).count()}
        for line in db.query(ShippingLine).filter(ShippingLine.active.is_(True)).order_by(ShippingLine.name).limit(10).all()
    ]
    sizes = {size: db.query(Container).filter(Container.size == size).count() for size in ("20ft", "40ft", "Other")}
    destuffing = {
        value: db.query(Destuffing).filter(Destuffing.status == value).count()
        for value in ("Pending", "In Progress", "Completed")
    }
    return {
        "period": {"start": start, "end": end},
        "kpis": {
            "received": total_received, "dispatched": dispatched, "inside": inside,
            "pending_destuffing": pending, "completed_destuffing": completed,
            "inventory_items": len(stocks), "cargo_quantity": cargo_quantity,
            "awaiting_gate_out": inside,
        },
        "monthly_movement": monthly, "inventory_movement": inventory_monthly,
        "shipping_lines": by_line,
        "container_sizes": sizes, "destuffing_status": destuffing,
    }


@app.get("/api/reports/container-movement")
def container_movement_report(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
    start_date: date = Query(default_factory=lambda: date.today().replace(day=1)),
    end_date: date = Query(default_factory=date.today),
):
    ins = db.query(Container).filter(func.date(Container.gate_in) >= start_date, func.date(Container.gate_in) <= end_date).order_by(Container.gate_in.desc()).all()
    outs = db.query(GateOut).filter(func.date(GateOut.gate_out) >= start_date, func.date(GateOut.gate_out) <= end_date).order_by(GateOut.gate_out.desc()).all()
    return {
        "start_date": start_date, "end_date": end_date,
        "received": [container_data(item) for item in ins],
        "dispatched": [{"container": event.container.number, "gate_out": event.gate_out, "truck_number": event.truck_number, "transporter": event.transporter, "destination": event.destination, "reference": event.dispatch_reference} for event in outs],
    }


@app.get("/api/reports/shipping-lines")
def shipping_line_report(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
    start_date: date | None = None, end_date: date | None = None,
):
    result = []
    for line in db.query(ShippingLine).order_by(ShippingLine.name).all():
        query = db.query(Container).filter(Container.shipping_line_id == line.id)
        if start_date:
            query = query.filter(func.date(Container.gate_in) >= start_date)
        if end_date:
            query = query.filter(func.date(Container.gate_in) <= end_date)
        result.append({"shipping_line": line.name, "code": line.code, "total": query.count(), "inside": query.filter(Container.status == "Inside").count(), "dispatched": query.filter(Container.status == "Dispatched").count()})
    return result


@app.get("/api/reports/container-sizes")
def container_size_report(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
):
    return [
        {
            "size": size,
            "total": db.query(Container).filter(Container.size == size).count(),
            "inside": db.query(Container).filter(Container.size == size, Container.status == "Inside").count(),
            "dispatched": db.query(Container).filter(Container.size == size, Container.status == "Dispatched").count(),
        }
        for size in ("20ft", "40ft", "Other")
    ]


@app.get("/api/reports/pending-containers")
def pending_container_report(
    db: Annotated[Session, Depends(get_db)], _: Annotated[User, Depends(current_user)],
):
    return [container_data(item) for item in db.query(Container).filter(
        Container.status == "Inside",
    ).order_by(Container.gate_in).all()]


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")), reload=True)
