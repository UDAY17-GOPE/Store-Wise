from datetime import date, timedelta
import random, os
from app import create_app
from app.models import db, Customer, Transaction

random.seed(42)
app=create_app()
with app.app_context():
    if Customer.query.count()>0:
        print('Database already contains data. Delete instance/storewise.db to reseed.')
        raise SystemExit
    names=['Aarav','Vivaan','Aditya','Arjun','Ishaan','Riya','Ananya','Diya','Meera','Aanya','Kabir','Reyansh','Sara','Kiara','Myra','Aditi','Rahul','Neha','Karan','Pooja','Rohan','Simran','Vikram','Nisha','Dev','Tanya','Manav','Ira','Yash','Sneha']
    cities=['Delhi','Noida','Ghaziabad','Lucknow','Jaipur','Gurugram']
    products=[('Laptop','Electronics',55000),('Headphones','Electronics',2500),('Phone','Electronics',28000),('Shoes','Fashion',3500),('T-Shirt','Fashion',1200),('Backpack','Fashion',2200),('Coffee Maker','Home',4800),('Blender','Home',3200),('Novel','Books',600),('Notebook','Books',250)]
    stores=['Central Store','Metro Store','City Mall']
    today=date.today()
    for i in range(30):
        c=Customer(customer_code=f'C{i+1001}',name=names[i],age=random.randint(18,60),gender=random.choice(['Male','Female']),city=random.choice(cities))
        db.session.add(c); db.session.flush()
        # Different natural purchase frequencies create meaningful clusters.
        count=random.randint(2,14)
        base_spend=random.choice([0.7,1.0,1.5,2.5])
        for j in range(count):
            days_ago=random.randint(5,180)
            p,cat,price=random.choice(products)
            qty=random.randint(1,2)
            total=round(price*qty*random.uniform(0.85,1.15)*base_spend,2)
            db.session.add(Transaction(customer_id=c.id,store=random.choice(stores),product=p,category=cat,purchase_date=today-timedelta(days=days_ago),quantity=qty,unit_price=price,total=total))
    db.session.commit()
    print('Seeded 30 customers and transactions.')
