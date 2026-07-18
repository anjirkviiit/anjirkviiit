import os
import sys
from datetime import datetime

from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from desktop.api_client import APIError, SalonProAPI

API_URL = os.getenv("SALONPRO_API_URL", "http://localhost:8000/api/v1")


class LoginDialog(QDialog):
    def __init__(self, api: SalonProAPI) -> None:
        super().__init__()
        self.api = api
        self.setWindowTitle("Sign in · SalonPro")
        self.setFixedWidth(400)
        layout = QVBoxLayout(self)
        title = QLabel("SalonPro AI")
        title.setObjectName("loginTitle")
        subtitle = QLabel("Enterprise salon operations")
        subtitle.setObjectName("muted")
        self.email = QLineEdit()
        self.email.setPlaceholderText("owner@salon.com")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Password")
        button = QPushButton("Sign in")
        button.clicked.connect(self.sign_in)
        self.password.returnPressed.connect(self.sign_in)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(18)
        layout.addWidget(QLabel("Email"))
        layout.addWidget(self.email)
        layout.addWidget(QLabel("Password"))
        layout.addWidget(self.password)
        layout.addSpacing(10)
        layout.addWidget(button)

    def sign_in(self) -> None:
        try:
            self.session = self.api.login(self.email.text(), self.password.text())
            self.accept()
        except APIError as exc:
            QMessageBox.warning(self, "Sign in failed", str(exc))


class FormDialog(QDialog):
    def __init__(self, title: str, fields: list[tuple[str, QWidget]]) -> None:
        super().__init__()
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        self.fields = dict(fields)
        layout = QFormLayout(self)
        for label, widget in fields:
            layout.addRow(label, widget)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)


class DataPage(QWidget):
    def __init__(self, title: str, columns: list[str], add_label: str | None = None) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        toolbar = QHBoxLayout()
        heading = QLabel(title)
        heading.setObjectName("pageTitle")
        toolbar.addWidget(heading)
        toolbar.addStretch()
        self.add_button = QPushButton(add_label) if add_label else None
        if self.add_button:
            toolbar.addWidget(self.add_button)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setObjectName("secondary")
        toolbar.addWidget(self.refresh_button)
        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addLayout(toolbar)
        layout.addWidget(self.table)

    def populate(self, rows: list[list[object]]) -> None:
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column_index, value in enumerate(row):
                item = QTableWidgetItem(str(value if value is not None else ""))
                self.table.setItem(row_index, column_index, item)


class MetricCard(QFrame):
    def __init__(self, label: str) -> None:
        super().__init__()
        self.setObjectName("metricCard")
        layout = QVBoxLayout(self)
        self.value = QLabel("—")
        self.value.setObjectName("metricValue")
        caption = QLabel(label)
        caption.setObjectName("muted")
        layout.addWidget(self.value)
        layout.addWidget(caption)


class MainWindow(QMainWindow):
    def __init__(self, api: SalonProAPI, session: dict) -> None:
        super().__init__()
        self.api = api
        self.session = session
        self.setWindowTitle("SalonPro AI Enterprise")
        self.resize(1280, 780)
        root = QWidget()
        shell = QHBoxLayout(root)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        menu = QVBoxLayout(sidebar)
        brand = QLabel("SalonPro AI")
        brand.setObjectName("brand")
        menu.addWidget(brand)
        menu.addWidget(QLabel(session["user_name"]))
        role = QLabel(session["role"].title())
        role.setObjectName("muted")
        menu.addWidget(role)
        menu.addSpacing(24)
        self.stack = QStackedWidget()
        pages = [
            ("Dashboard", self.build_dashboard()),
            ("Customers", self.build_customers()),
            ("Appointments", self.build_appointments()),
            ("Checkout", self.build_invoices()),
            ("Inventory", self.build_products()),
            ("AI Insights", self.build_insights()),
        ]
        for index, (label, page) in enumerate(pages):
            button = QPushButton(label)
            button.setObjectName("navButton")
            button.clicked.connect(lambda checked=False, i=index: self.show_page(i))
            menu.addWidget(button)
            self.stack.addWidget(page)
        menu.addStretch()
        shell.addWidget(sidebar)
        shell.addWidget(self.stack)
        self.setCentralWidget(root)
        self.show_page(0)

    def show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        refresh = [
            self.load_dashboard,
            self.load_customers,
            self.load_appointments,
            self.load_invoices,
            self.load_products,
            self.load_insights,
        ][index]
        refresh()

    def build_dashboard(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        title = QLabel("Today at a glance")
        title.setObjectName("pageTitle")
        cards = QHBoxLayout()
        self.appointments_card = MetricCard("Appointments today")
        self.sales_card = MetricCard("Sales today")
        self.stock_card = MetricCard("Low-stock products")
        for card in (self.appointments_card, self.sales_card, self.stock_card):
            cards.addWidget(card)
        layout.addWidget(title)
        layout.addLayout(cards)
        layout.addStretch()
        return page

    def build_customers(self) -> DataPage:
        page = DataPage(
            "Customers", ["Name", "Phone", "Email", "Points", "Marketing"], "New customer"
        )
        page.add_button.clicked.connect(self.add_customer)
        page.refresh_button.clicked.connect(self.load_customers)
        self.customers_page = page
        return page

    def build_appointments(self) -> DataPage:
        page = DataPage(
            "Appointments",
            ["Date & time", "Customer", "Service", "Staff", "Status"],
            "Book appointment",
        )
        page.add_button.clicked.connect(self.add_appointment)
        page.refresh_button.clicked.connect(self.load_appointments)
        self.appointments_page = page
        return page

    def build_invoices(self) -> DataPage:
        page = DataPage("Checkout", ["Created", "Customer ID", "Status", "Total"], "New checkout")
        page.add_button.clicked.connect(self.checkout)
        page.refresh_button.clicked.connect(self.load_invoices)
        self.invoices_page = page
        return page

    def build_products(self) -> DataPage:
        page = DataPage(
            "Inventory",
            ["SKU", "Product", "Retail price", "In stock", "Reorder at"],
            "New product",
        )
        page.add_button.clicked.connect(self.add_product)
        page.refresh_button.clicked.connect(self.load_products)
        self.products_page = page
        return page

    def build_insights(self) -> DataPage:
        page = DataPage("AI sales forecast", ["Month", "Forecast sales"])
        page.refresh_button.clicked.connect(self.load_insights)
        self.insights_page = page
        return page

    def safely(self, function) -> None:
        try:
            function()
        except APIError as exc:
            QMessageBox.warning(self, "SalonPro", str(exc))

    def load_dashboard(self) -> None:
        def run() -> None:
            data = self.api.get("/dashboard")
            self.appointments_card.value.setText(str(data["appointments_today"]))
            self.sales_card.value.setText(data["sales_today"])
            self.stock_card.value.setText(str(data["low_stock_products"]))

        self.safely(run)

    def load_customers(self) -> None:
        self.safely(
            lambda: self.customers_page.populate(
                [
                    [
                        c["full_name"],
                        c["phone"],
                        c.get("email"),
                        c["loyalty_points"],
                        "Yes" if c["marketing_consent"] else "No",
                    ]
                    for c in self.api.get("/customers")
                ]
            )
        )

    def load_appointments(self) -> None:
        self.safely(
            lambda: self.appointments_page.populate(
                [
                    [
                        datetime.fromisoformat(a["starts_at"]).strftime("%d %b %Y %H:%M"),
                        a["customer"]["full_name"],
                        a["service"]["name"],
                        a["staff"]["full_name"],
                        a["status"].replace("_", " ").title(),
                    ]
                    for a in self.api.get("/appointments")
                ]
            )
        )

    def load_invoices(self) -> None:
        self.safely(
            lambda: self.invoices_page.populate(
                [
                    [
                        i["created_at"][:16].replace("T", " "),
                        i["customer_id"],
                        i["status"],
                        i["total"],
                    ]
                    for i in self.api.get("/invoices")
                ]
            )
        )

    def load_products(self) -> None:
        self.safely(
            lambda: self.products_page.populate(
                [
                    [
                        p["sku"],
                        p["name"],
                        p["retail_price"],
                        p["stock_quantity"],
                        p["reorder_level"],
                    ]
                    for p in self.api.get("/products")
                ]
            )
        )

    def load_insights(self) -> None:
        self.safely(
            lambda: self.insights_page.populate(
                [
                    [p["period"], p["forecast_sales"]]
                    for p in self.api.get("/analytics/sales-forecast")
                ]
            )
        )

    def add_customer(self) -> None:
        name, phone, email = QLineEdit(), QLineEdit(), QLineEdit()
        dialog = FormDialog(
            "New customer", [("Full name", name), ("Phone", phone), ("Email", email)]
        )
        if dialog.exec():
            self.safely(
                lambda: (
                    self.api.post(
                        "/customers",
                        {
                            "full_name": name.text(),
                            "phone": phone.text(),
                            "email": email.text() or None,
                        },
                    ),
                    self.load_customers(),
                )
            )

    def add_product(self) -> None:
        sku, name, price = QLineEdit(), QLineEdit(), QLineEdit()
        stock = QSpinBox()
        stock.setMaximum(1_000_000)
        dialog = FormDialog(
            "New product",
            [("SKU", sku), ("Name", name), ("Retail price", price), ("Opening stock", stock)],
        )
        if dialog.exec():
            self.safely(
                lambda: (
                    self.api.post(
                        "/products",
                        {
                            "sku": sku.text(),
                            "name": name.text(),
                            "retail_price": price.text(),
                            "stock_quantity": stock.value(),
                        },
                    ),
                    self.load_products(),
                )
            )

    def add_appointment(self) -> None:
        try:
            customers = self.api.get("/customers")
            services = self.api.get("/services")
            users = self.api.get("/users")
        except APIError as exc:
            QMessageBox.warning(self, "SalonPro", str(exc))
            return
        customer, service, staff = QComboBox(), QComboBox(), QComboBox()
        for value in customers:
            customer.addItem(value["full_name"], value["id"])
        for value in services:
            service.addItem(value["name"], value["id"])
        for value in users:
            staff.addItem(value["full_name"], value["id"])
        starts = QDateTimeEdit()
        starts.setCalendarPopup(True)
        starts.setDateTime(datetime.now())
        dialog = FormDialog(
            "Book appointment",
            [("Customer", customer), ("Service", service), ("Staff", staff), ("Starts", starts)],
        )
        if dialog.exec():
            self.safely(
                lambda: (
                    self.api.post(
                        "/appointments",
                        {
                            "customer_id": customer.currentData(),
                            "service_id": service.currentData(),
                            "staff_id": staff.currentData(),
                            "starts_at": starts.dateTime().toPython().astimezone().isoformat(),
                        },
                    ),
                    self.load_appointments(),
                )
            )

    def checkout(self) -> None:
        try:
            customers = self.api.get("/customers")
            services = self.api.get("/services")
        except APIError as exc:
            QMessageBox.warning(self, "SalonPro", str(exc))
            return
        customer, service = QComboBox(), QComboBox()
        for value in customers:
            customer.addItem(value["full_name"], value["id"])
        for value in services:
            service.addItem(f"{value['name']} · {value['price']}", value)
        dialog = FormDialog("New checkout", [("Customer", customer), ("Service", service)])
        if dialog.exec():

            def run() -> None:
                selected = service.currentData()
                invoice = self.api.post(
                    "/invoices",
                    {
                        "customer_id": customer.currentData(),
                        "items": [
                            {"item_type": "service", "reference_id": selected["id"], "quantity": 1}
                        ],
                    },
                )
                self.api.post(
                    f"/invoices/{invoice['id']}/payments",
                    {"amount": invoice["total"], "method": "cash"},
                )
                QMessageBox.information(self, "Checkout complete", f"Paid {invoice['total']}")
                self.load_invoices()

            self.safely(run)


STYLESHEET = """
QWidget { font-family: "Segoe UI"; font-size: 14px; color: #1f2937; background: #f7f7fb; }
#sidebar { background: #17152b; }
#sidebar QLabel { color: white; background: transparent; }
#brand { font-size: 22px; font-weight: 700; padding: 16px 0; }
#muted { color: #8b8aa3; }
#loginTitle, #pageTitle { font-size: 26px; font-weight: 700; }
QPushButton { background: #6d5ce7; color: white; border: 0; border-radius: 7px; padding: 10px 16px; }
QPushButton:hover { background: #5948d6; }
#navButton { background: transparent; text-align: left; padding: 11px; }
#navButton:hover { background: #292642; }
#secondary { background: #e8e6f8; color: #4938bd; }
QLineEdit, QComboBox, QDateTimeEdit, QSpinBox {
  background: white; border: 1px solid #d9d8e3; border-radius: 6px; padding: 9px;
}
QTableWidget { background: white; border: 1px solid #e4e3ea; border-radius: 8px; gridline-color: #eeeef3; }
QHeaderView::section { background: #f0eff6; padding: 9px; border: 0; font-weight: 600; }
#metricCard { background: white; border: 1px solid #e4e3ea; border-radius: 10px; padding: 16px; }
#metricValue { font-size: 30px; font-weight: 700; color: #4938bd; background: transparent; }
"""


def run() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)
    api = SalonProAPI(API_URL)
    login = LoginDialog(api)
    if login.exec() != QDialog.DialogCode.Accepted:
        return 0
    window = MainWindow(api, login.session)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
