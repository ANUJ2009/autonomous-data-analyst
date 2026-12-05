from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent / 'datasets'
ROOT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(71)

# 1) E-commerce: transaction grain, promotions, product/category/region dimensions.
n = 180
products = np.array(['Laptop','Phone','Tablet','Monitor','Chair','Desk'])
cats = {'Laptop':'Electronics','Phone':'Electronics','Tablet':'Electronics','Monitor':'Electronics','Chair':'Furniture','Desk':'Furniture'}
regions = np.array(['North','South','East','West'])
p = rng.choice(products, n)
qty = rng.integers(1, 6, n)
unit = pd.Series(p).map({'Laptop':70000,'Phone':30000,'Tablet':22000,'Monitor':18000,'Chair':7000,'Desk':12000}).to_numpy()
discount = rng.choice([0, .05, .10, .15], n, p=[.45,.25,.2,.1])
revenue = qty * unit * (1-discount)
cost = revenue * rng.uniform(.58,.82,n)
dates = pd.date_range('2026-01-01', periods=90).to_numpy()[rng.integers(0,90,n)]
ecom = pd.DataFrame({'order_id':np.arange(50001,50001+n),'order_date':pd.to_datetime(dates).strftime('%Y-%m-%d'),'customer_id':[f'C{x:04d}' for x in rng.integers(1,90,n)],'product':p,'category':[cats[x] for x in p],'region':rng.choice(regions,n),'quantity':qty,'revenue':revenue.round(2),'cost':cost.round(2),'discount':discount})
ecom.to_csv(ROOT/'ecommerce.csv', index=False)

# 2) Finance: portfolio/trade-like business data with profit, fees and returns.
n = 220
assets = np.array(['Equity','Bond','ETF','Commodity','FX'])
asset = rng.choice(assets,n,p=[.35,.25,.2,.1,.1])
notional = rng.lognormal(11.0,.55,n)
ret = rng.normal(.012,.035,n)
fees = notional * rng.uniform(.0005,.003,n)
pnl = notional*ret - fees
finance = pd.DataFrame({'trade_id':np.arange(80001,80001+n),'trade_date':pd.date_range('2026-01-01', periods=n, freq='D').strftime('%Y-%m-%d'),'portfolio':rng.choice(['Alpha','Beta','Gamma','Delta'],n),'asset_class':asset,'region':rng.choice(['APAC','EMEA','Americas'],n),'notional':notional.round(2),'return_rate':ret.round(5),'fees':fees.round(2),'pnl':pnl.round(2)})
finance.to_csv(ROOT/'finance.csv', index=False)

# 3) Marketing: campaigns, channel, spend, leads, conversions, revenue.
n = 160
channel = rng.choice(['Search','Social','Email','Affiliate','Display'],n)
spend = rng.lognormal(9.0,.7,n)
leads = rng.poisson(80,n)+5
conv = rng.binomial(leads, rng.uniform(.03,.14,n))
marketing = pd.DataFrame({'campaign_id':np.arange(90001,90001+n),'campaign_date':pd.date_range('2026-01-01', periods=160, freq='D').strftime('%Y-%m-%d'),'channel':channel,'campaign_type':rng.choice(['Brand','Performance','Retention'],n),'region':rng.choice(['North','South','East','West'],n),'spend':spend.round(2),'leads':leads,'conversions':conv,'revenue':(conv*rng.uniform(900,1800,n)).round(2)})
marketing.to_csv(ROOT/'marketing.csv', index=False)

# 4) Operations: fulfillment/warehouse performance.
n = 200
orders = rng.integers(20,80,n)
fulfilled = np.maximum(0, orders-rng.integers(0,8,n))
ops = pd.DataFrame({'shipment_id':np.arange(70001,70001+n),'ship_date':pd.date_range('2026-02-01', periods=n, freq='D').strftime('%Y-%m-%d'),'warehouse':rng.choice(['WH-N','WH-S','WH-E','WH-W'],n),'region':rng.choice(['North','South','East','West'],n),'orders':orders,'fulfilled_orders':fulfilled,'delay_hours':rng.gamma(2.0,5.0,n).round(2),'handling_cost':(orders*rng.uniform(80,180,n)).round(2)})
ops.to_csv(ROOT/'operations.csv', index=False)

# 5) Messy dataset: realistic representation problems; no automatic business-rule mutation.
messy = ecom.head(55).copy()
messy.loc[2,'product'] = ' Laptop '
messy.loc[3,'product'] = 'laptop'
messy.loc[7,'revenue'] = '125000'
messy.loc[8,'revenue'] = ' 98000 '
messy.loc[10,'order_date'] = '2026/02/15'
messy.loc[12,'customer_id'] = ''
messy.loc[15,'region'] = ' north '
messy.loc[20,'quantity'] = np.nan
messy.loc[25,'cost'] = -500
messy = pd.concat([messy, messy.iloc[[0]]], ignore_index=True)
messy.to_csv(ROOT/'messy_ecommerce.csv', index=False)

# 6) Larger dataset: 5k rows for scalability sanity check.
n = 5000
lp = rng.choice(products,n)
q = rng.integers(1,8,n)
u = pd.Series(lp).map({'Laptop':70000,'Phone':30000,'Tablet':22000,'Monitor':18000,'Chair':7000,'Desk':12000}).to_numpy()
large = pd.DataFrame({'order_id':np.arange(100001,100001+n),'order_date':pd.date_range('2025-01-01', periods=n, freq='h').strftime('%Y-%m-%d %H:%M:%S'),'customer_id':[f'C{x:05d}' for x in rng.integers(1,1200,n)],'product':lp,'category':[cats[x] for x in lp],'region':rng.choice(regions,n),'quantity':q,'revenue':(q*u*rng.uniform(.85,1.0,n)).round(2),'cost':(q*u*rng.uniform(.55,.8,n)).round(2),'discount':rng.uniform(0,.2,n).round(4)})
large.to_csv(ROOT/'large_ecommerce_5k.csv', index=False)

# Excel variant validates the supported XLSX ingestion path.
ecom.head(40).to_excel(ROOT/'ecommerce_sample.xlsx', index=False)
print('Generated:', ', '.join(p.name for p in sorted(ROOT.iterdir())))
