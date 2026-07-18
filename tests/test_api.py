from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.main import app


def test_bootstrap_login_and_customer_workflow() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    def test_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    try:
        with TestClient(app) as client:
            bootstrap = client.post(
                "/api/v1/auth/bootstrap",
                json={
                    "salon_name": "Integration Salon",
                    "owner_name": "Test Owner",
                    "email": "owner@example.com",
                    "password": "a-secure-test-password",
                    "currency": "USD",
                },
            )
            assert bootstrap.status_code == 201

            login = client.post(
                "/api/v1/auth/token",
                data={"username": "owner@example.com", "password": "a-secure-test-password"},
            )
            assert login.status_code == 200
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

            created = client.post(
                "/api/v1/customers",
                headers=headers,
                json={
                    "full_name": "Ada Customer",
                    "phone": "+15550001111",
                    "marketing_consent": True,
                },
            )
            assert created.status_code == 201
            assert created.json()["loyalty_points"] == 0
            customer_id = created.json()["id"]

            customers = client.get("/api/v1/customers", headers=headers)
            assert customers.status_code == 200
            assert customers.json()[0]["full_name"] == "Ada Customer"

            service = client.post(
                "/api/v1/services",
                headers=headers,
                json={"name": "Signature Cut", "duration_minutes": 60, "price": "75.00"},
            )
            assert service.status_code == 201

            invoice = client.post(
                "/api/v1/invoices",
                headers=headers,
                json={
                    "customer_id": customer_id,
                    "items": [
                        {
                            "item_type": "service",
                            "reference_id": service.json()["id"],
                            "quantity": 1,
                        }
                    ],
                    "tax_rate": "0.10",
                },
            )
            assert invoice.status_code == 201
            assert invoice.json()["total"] == "82.50"

            payment = client.post(
                f"/api/v1/invoices/{invoice.json()['id']}/payments",
                headers=headers,
                json={"amount": "82.50", "method": "card"},
            )
            assert payment.status_code == 200
            assert payment.json()["status"] == "paid"

            customers = client.get("/api/v1/customers", headers=headers)
            assert customers.json()[0]["loyalty_points"] == 82
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
