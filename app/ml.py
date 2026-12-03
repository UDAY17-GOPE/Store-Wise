from datetime import date
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import silhouette_score, accuracy_score
from .models import Customer, Transaction

FEATURES = ['recency_days','frequency','monetary','avg_order_value']

def customer_features():
    customers = Customer.query.all()
    today = date.today()
    rows=[]
    for c in customers:
        tx = Transaction.query.filter_by(customer_id=c.id).order_by(Transaction.purchase_date).all()
        if not tx: continue
        dates=[t.purchase_date for t in tx]
        total=sum(t.total for t in tx)
        rows.append({'customer_id':c.id,'customer_code':c.customer_code,'name':c.name,
                     'recency_days':max(0,(today-dates[-1]).days),'frequency':len(tx),
                     'monetary':round(total,2),'avg_order_value':round(total/len(tx),2)})
    return pd.DataFrame(rows)

def run_kmeans(n_clusters=3):
    df=customer_features()
    if len(df)<n_clusters: return {'ok':False,'message':f'Need at least {n_clusters} customers with transactions.'}
    X=df[FEATURES].values
    scaler=StandardScaler(); Xs=scaler.fit_transform(X)
    model=KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    labels=model.fit_predict(Xs)
    df['cluster']=labels
    # Label clusters descriptively by mean monetary/frequency/recency.
    summary=df.groupby('cluster')[FEATURES].mean().sort_values('monetary', ascending=False)
    names={}
    ordered=list(summary.index)
    if len(ordered)>=1: names[ordered[0]]='High Value'
    if len(ordered)>=2: names[ordered[-1]]='Occasional'
    for cl in ordered[1:-1]: names[cl]='Regular'
    for _,r in df.iterrows():
        c=Customer.query.get(int(r.customer_id))
        c.cluster=int(r.cluster); c.segment=names[int(r.cluster)]
    from .models import db
    db.session.commit()
    sil=round(float(silhouette_score(Xs,labels)),3) if len(set(labels))>1 else 0
    return {'ok':True,'df':df,'names':names,'silhouette':sil,'inertia':round(float(model.inertia_),2)}

def next_purchase_model():
    df=customer_features()
    if len(df)<6: return {'ok':False,'message':'Need at least 6 customers for the prediction model.'}
    # Label: whether customer purchased again within 30 days after a historical transaction.
    rows=[]
    for c in Customer.query.all():
        tx=Transaction.query.filter_by(customer_id=c.id).order_by(Transaction.purchase_date).all()
        if len(tx)<2: continue
        for i in range(len(tx)-1):
            gap=(tx[i+1].purchase_date-tx[i].purchase_date).days
            history=tx[:i+1]
            total=sum(x.total for x in history)
            rows.append({'recency_days':(date.today()-tx[i].purchase_date).days,
                         'frequency':len(history),'monetary':total,
                         'avg_order_value':total/len(history),
                         'gap':gap,'target':1 if gap<=30 else 0})
    train=pd.DataFrame(rows)
    if len(train)<12 or train.target.nunique()<2:
        return {'ok':False,'message':'Not enough historical repeat-purchase variation to train the prediction model.'}
    X=train[FEATURES]; y=train.target
    model=RandomForestClassifier(n_estimators=150, random_state=42, class_weight='balanced')
    model.fit(X,y)
    live=df.copy(); live['probability']=model.predict_proba(live[FEATURES])[:,1]*100
    live['probability']=live.probability.round(1)
    live['prediction']=np.where(live.probability>=50,'Likely within 30 days','Less likely within 30 days')
    return {'ok':True,'df':live,'accuracy':None,'model':'Random Forest classifier'}

def dashboard_data():
    tx=Transaction.query.all()
    revenue=sum(t.total for t in tx); orders=len(tx); customers=Customer.query.count()
    by_store={}
    by_category={}
    monthly={}
    for t in tx:
        by_store[t.store]=by_store.get(t.store,0)+t.total
        by_category[t.category]=by_category.get(t.category,0)+t.total
        key=t.purchase_date.strftime('%Y-%m')
        monthly[key]=monthly.get(key,0)+t.total
    return {'revenue':round(revenue,2),'orders':orders,'customers':customers,
            'avg_order':round(revenue/orders,2) if orders else 0,
            'by_store':dict(sorted(by_store.items(),key=lambda x:x[1],reverse=True)),
            'by_category':dict(sorted(by_category.items(),key=lambda x:x[1],reverse=True)),
            'monthly':dict(sorted(monthly.items()))}
