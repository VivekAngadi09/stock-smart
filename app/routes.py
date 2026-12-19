from .ai_service import answer_question
from datetime import datetime, date, timedelta
from flask import (Blueprint, render_template, request,
                   redirect, url_for, flash)
from sqlalchemy import func
from .extensions import db
from .models import Product, Sale, SaleItem, Purchase

main = Blueprint("main", __name__)
from flask_login import login_required
from .auth import owner_required

main = Blueprint("main", __name__)


@main.before_request
@login_required
def require_login():
    pass
@main.route("/")
def home():
    products = Product.query.all()
    return render_template("products.html", products=products)


@main.route("/add", methods=["POST"])
@owner_required
def add_product():
    barcode = request.form.get("barcode", "").strip() or None
    if barcode and Product.query.filter_by(barcode=barcode).first():
        flash(f"Barcode {barcode} is already used by another product.")
        return redirect(url_for("main.home"))

    product = Product(
        name=request.form["name"],
        category=request.form["category"],
        barcode=barcode,
        price=float(request.form["price"]),
        stock=int(request.form["stock"]),
    )
    db.session.add(product)
    db.session.commit()
    return redirect(url_for("main.home"))

@main.route("/edit/<int:id>", methods=["GET", "POST"])
@owner_required
def edit_product(id):
    product = db.get_or_404(Product, id)
    if request.method == "POST":
        barcode = request.form.get("barcode", "").strip() or None
        if barcode and Product.query.filter(
                Product.barcode == barcode, Product.id != id).first():
            flash(f"Barcode {barcode} is already used by another product.")
            return redirect(url_for("main.edit_product", id=id))

        product.name = request.form["name"]
        product.category = request.form["category"]
        product.barcode = barcode
        product.price = float(request.form["price"])
        product.stock = int(request.form["stock"])
        db.session.commit()
        return redirect(url_for("main.home"))
    return render_template("edit.html", product=product)

@main.route("/delete/<int:id>", methods=["POST"])
@owner_required
def delete_product(id):
    product = db.get_or_404(Product, id)
    db.session.delete(product)
    db.session.commit()
    return redirect(url_for("main.home"))

@main.route("/billing", methods=["GET", "POST"])
def billing():
    products = Product.query.filter(Product.stock > 0).all()

    if request.method == "POST":
        chosen = []
        for p in products:
            qty = int(request.form.get(f"qty_{p.id}") or 0)
            if qty > 0:
                if qty > p.stock:
                    flash(f"Only {p.stock} of {p.name} in stock.")
                    return redirect(url_for("main.billing"))
                chosen.append((p, qty))

        if not chosen:
            flash("Please select at least one item.")
            return redirect(url_for("main.billing"))

        sale = Sale()
        db.session.add(sale)
        total = 0
        for p, qty in chosen:
            db.session.add(SaleItem(sale=sale, product=p,
                                    quantity=qty, unit_price=p.price))
            p.stock -= qty
            total += p.price * qty
        sale.total = total
        db.session.commit()
        return redirect(url_for("main.invoice", id=sale.id))

    return render_template("billing.html", products=products)


@main.route("/invoice/<int:id>")
def invoice(id):
    sale = db.get_or_404(Sale, id)
    return render_template("invoice.html", sale=sale)


@main.route("/sales")
def sales():
    all_sales = Sale.query.order_by(Sale.date.desc()).all()
    return render_template("sales.html", sales=all_sales)

@main.route("/dashboard")
@owner_required
def dashboard():
    today = date.today()
    start_today = datetime.combine(today, datetime.min.time())

    # 1. Today's numbers
    today_total = db.session.query(
        func.coalesce(func.sum(Sale.total), 0)
    ).filter(Sale.date >= start_today).scalar()
    today_count = Sale.query.filter(Sale.date >= start_today).count()

    # 2. Low stock items
    low_stock = Product.query.filter(Product.stock < 15).order_by(Product.stock).all()

    # 3. Top 5 best sellers (by units sold)
    top = (
        db.session.query(Product.name, func.sum(SaleItem.quantity).label("units"))
        .join(SaleItem, SaleItem.product_id == Product.id)
        .group_by(Product.id)
        .order_by(func.sum(SaleItem.quantity).desc())
        .limit(5)
        .all()
    )

    # 4. Sales for the last 7 days (for the chart)
    labels, values = [], []
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        start = datetime.combine(day, datetime.min.time())
        end = start + timedelta(days=1)
        total = db.session.query(
            func.coalesce(func.sum(Sale.total), 0)
        ).filter(Sale.date >= start, Sale.date < end).scalar()
        labels.append(day.strftime("%d %b"))
        values.append(float(total))

    return render_template(
        "dashboard.html",
        today_total=today_total,
        today_count=today_count,
        low_stock=low_stock,
        top=top,
        labels=labels,
        values=values,
    )

@main.route("/purchases", methods=["GET", "POST"])
@owner_required
def purchases():
    if request.method == "POST":
        product = db.get_or_404(Product, int(request.form["product_id"]))
        qty = int(request.form["quantity"])
        cost = float(request.form["unit_cost"])

        if qty <= 0 or cost < 0:
            flash("Quantity must be above 0 and cost cannot be negative.")
            return redirect(url_for("main.purchases"))

        db.session.add(Purchase(
            product=product,
            quantity=qty,
            unit_cost=cost,
            supplier=request.form["supplier"].strip(),
        ))
        product.stock += qty
        db.session.commit()
        flash(f"Added {qty} units to {product.name}.")
        return redirect(url_for("main.purchases"))

    products = Product.query.order_by(Product.name).all()
    history = Purchase.query.order_by(Purchase.date.desc()).all()
    return render_template("purchases.html", products=products, history=history)

@main.route("/ask", methods=["GET", "POST"])
@owner_required
def ask():
    result = None
    question = ""
    if request.method == "POST":
        question = request.form["question"].strip()
        if question:
            try:
                result = answer_question(question)
            except Exception as e:
                print("AI error:", e)
                flash("The AI service couldn't answer right now. "
                      "Check your key and model name in .env and try again.")
    return render_template("ask.html", result=result, question=question)