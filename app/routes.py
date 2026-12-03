from io import BytesIO
from datetime import datetime

import pandas as pd
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from sqlalchemy.exc import SQLAlchemyError

from .models import db, Customer, Transaction
from .ml import dashboard_data, run_kmeans, customer_features, next_purchase_model
from sqlalchemy import func

main=Blueprint('main',__name__)

@main.route('/')
def home(): return render_template('index.html')
@main.route('/dashboard')
def dashboard(): return render_template('dashboard.html')
@main.route('/customers')
def customers(): return render_template('customers.html')
@main.route('/segmentation')
def segmentation(): return render_template('segmentation.html')
@main.route('/predictions')
def predictions(): return render_template('predictions.html')
@main.route('/products')
def products(): return render_template('products.html')
@main.route('/chatbot')
def chatbot(): return render_template('chatbot.html')
@main.route('/reports')
def reports(): return render_template('reports.html')

@main.route('/api/upload-csv', methods=['POST'])
def upload_csv():
    file = request.files.get('csv_file')
    if file is None or not file.filename:
        flash('Please choose a CSV file.', 'error')
        return redirect(url_for('main.reports'))
    if not file.filename.lower().endswith('.csv'):
        flash('Only CSV (.csv) files are supported.', 'error')
        return redirect(url_for('main.reports'))

    required = [
        'customer_id', 'store', 'product', 'category',
        'purchase_date', 'quantity', 'unit_price', 'total'
    ]
    try:
        df = pd.read_csv(BytesIO(file.read()))
        missing = [column for column in required if column not in df.columns]
        if missing:
            flash(f"Missing required columns: {', '.join(missing)}", 'error')
            return redirect(url_for('main.reports'))
        if df.empty:
            flash('The CSV file contains no transaction rows.', 'error')
            return redirect(url_for('main.reports'))

        df = df[required].copy()
        df['purchase_date'] = pd.to_datetime(df['purchase_date'], errors='coerce')
        numeric_columns = ['customer_id', 'quantity', 'unit_price', 'total']
        df[numeric_columns] = df[numeric_columns].apply(pd.to_numeric, errors='coerce')

        if df[required].isna().any().any():
            flash('The CSV contains missing or invalid values. Check customer ID, dates, quantities, prices and totals.', 'error')
            return redirect(url_for('main.reports'))
        if (df['customer_id'] <= 0).any() or (df['customer_id'] % 1 != 0).any():
            flash('customer_id must contain positive whole numbers.', 'error')
            return redirect(url_for('main.reports'))
        if (df['quantity'] <= 0).any() or (df['quantity'] % 1 != 0).any():
            flash('quantity must contain positive whole numbers.', 'error')
            return redirect(url_for('main.reports'))
        if (df['unit_price'] < 0).any() or (df['total'] < 0).any():
            flash('unit_price and total cannot be negative.', 'error')
            return redirect(url_for('main.reports'))
        text_columns = ['store', 'product', 'category']
        if df[text_columns].apply(lambda column: column.astype(str).str.strip().eq('').any()).any():
            flash('store, product and category cannot be empty.', 'error')
            return redirect(url_for('main.reports'))

        mode = request.form.get('import_mode', 'append')
        if mode not in ('append', 'replace'):
            flash('Invalid import mode.', 'error')
            return redirect(url_for('main.reports'))

        if mode == 'replace':
            db.session.query(Transaction).delete()
            db.session.query(Customer).delete()
            db.session.flush()

        customer_cache = {}
        imported = 0
        for row in df.itertuples(index=False):
            external_id = str(int(row.customer_id))
            customer = customer_cache.get(external_id)
            if customer is None:
                customer = Customer.query.filter_by(id=int(row.customer_id)).first()
                if customer is None:
                    customer_code = f'C{external_id}'
                    customer = Customer.query.filter_by(customer_code=customer_code).first()
                if customer is None:
                    customer = Customer(
                        customer_code=customer_code,
                        name=f'Customer {external_id}',
                        age=30,
                        gender='Unknown',
                        city='Unknown'
                    )
                    db.session.add(customer)
                    db.session.flush()
                customer_cache[external_id] = customer

            db.session.add(Transaction(
                customer_id=customer.id,
                store=str(row.store).strip(),
                product=str(row.product).strip(),
                category=str(row.category).strip(),
                purchase_date=row.purchase_date.date(),
                quantity=int(row.quantity),
                unit_price=float(row.unit_price),
                total=float(row.total)
            ))
            imported += 1

        db.session.commit()
        action = 'replaced the existing data with' if mode == 'replace' else 'added'
        flash(f'Successfully {action} {imported} transactions.', 'success')
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError, TypeError, OverflowError) as exc:
        db.session.rollback()
        flash(f'Unable to import CSV: {exc}', 'error')
    except SQLAlchemyError as exc:
        db.session.rollback()
        flash(f'Unable to import CSV: {exc}', 'error')

    return redirect(url_for('main.reports'))

@main.route('/api/dashboard')
def api_dashboard(): return jsonify(dashboard_data())

@main.route('/api/customers')
def api_customers():
    df=customer_features()
    return jsonify([] if df.empty else df.to_dict('records'))

@main.route('/api/segmentation/run',methods=['POST'])
def api_segmentation():
    n=int(request.json.get('clusters',3)) if request.is_json else 3
    n=max(2,min(8,n)); r=run_kmeans(n)
    if not r['ok']: return jsonify(r),400
    return jsonify({'ok':True,'silhouette':r['silhouette'],'inertia':r['inertia'],
                    'clusters':r['df'].to_dict('records'),'names':r['names']})

@main.route('/api/predictions')
def api_predictions():
    r=next_purchase_model()
    if not r['ok']: return jsonify(r),400
    return jsonify({'ok':True,'model':r['model'],'predictions':r['df'].to_dict('records')})

@main.route('/api/products')
def api_products():
    rows=db.session.query(Transaction.product,Transaction.category,func.sum(Transaction.quantity).label('qty'),func.sum(Transaction.total).label('revenue')).group_by(Transaction.product,Transaction.category).order_by(func.sum(Transaction.total).desc()).all()
    return jsonify([{'product':p,'category':c,'quantity':int(q),'revenue':round(float(r),2)} for p,c,q,r in rows])

@main.route('/api/chat',methods=['POST'])
def api_chat():
    msg=(request.json.get('message') or '').lower().strip()
    d=dashboard_data()
    if any(x in msg for x in ['total sales','total revenue','revenue']):
        ans=f"Total revenue in the current dataset is ₹{d['revenue']:,.2f} across {d['orders']} orders."
    elif 'customer' in msg and ('how many' in msg or 'number' in msg or 'count' in msg):
        ans=f"There are {d['customers']} customers in the dataset."
    elif 'store' in msg and ('best' in msg or 'highest' in msg or 'top' in msg):
        s=next(iter(d['by_store'].items()),None); ans=f"The highest-revenue store in the current dataset is {s[0]} with ₹{s[1]:,.2f}." if s else 'No store data is available.'
    elif 'category' in msg and ('best' in msg or 'highest' in msg or 'top' in msg):
        s=next(iter(d['by_category'].items()),None); ans=f"The highest-revenue category is {s[0]} with ₹{s[1]:,.2f}." if s else 'No category data is available.'
    elif 'segment' in msg or 'cluster' in msg:
        r=run_kmeans(3); ans=f"K-Means segmentation is ready with silhouette score {r.get('silhouette','N/A')}. Open Customer Segments to inspect the clusters." if r.get('ok') else r['message']
    elif 'predict' in msg or 'next purchase' in msg:
        r=next_purchase_model(); ans='The next-purchase prediction model is available on the Predictions page.' if r.get('ok') else r['message']
    elif 'help' in msg or 'hello' in msg or 'hi' in msg:
        ans='Hello! Ask me about sales, customers, stores, categories, K-Means segments, or next-purchase predictions.'
    else:
        ans='I can answer about total sales, customer counts, top stores/categories, K-Means segments, and next-purchase predictions. Try: “What are total sales?”'
    return jsonify({'answer':ans})
