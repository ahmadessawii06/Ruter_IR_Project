from datetime import date
from collections import Counter
from ir.parser import iter_articles, clean, article
from ir.temporal import resolve, extract
from ir.geo import norm
from ir.evaluate import prf, rank_metrics
from ir import search
from ir.config import ROOT
import json

REF=date(1987,2,26)
def test_collection():
    stats=Counter(); docs=list(iter_articles(ROOT/'data/data-project-IR.zip',stats)); assert len(docs)==21578
    assert len({d['id'] for d in docs})==21578 and stats['files']==22
    assert stats['missing_raw_title']==737 and stats['missing_raw_body']==2535 and stats['malformed_time']==1
    assert docs[0]['title']=='BAHIA COCOA REVIEW' and docs[0]['places']==['el-salvador','usa','uruguay']
    assert next(d for d in docs if d['id']=='17192')['date']=='1987-03-31T00:00:00'
def test_dates():
    assert resolve('February 22',REF)==(date(1987,2,22),)*2
    assert resolve('early January',REF)==(date(1987,1,5),)*2
    assert resolve('last year',REF)==(date(1986,1,1),date(1986,12,31))
    assert resolve('the week ended February 22',REF)==(date(1987,2,16),date(1987,2,22))
    assert resolve('last week of March 1987',REF)==(date(1987,3,25),date(1987,3,31))
    assert resolve('15 June 1987',REF)==(date(1987,6,15),)*2
    assert resolve('February 1987',REF)==(date(1987,2,1),date(1987,2,28))
    assert resolve('last Tuesday',REF)==(date(1987,2,24),)*2
    assert resolve('next month',REF)==(date(1987,3,1),date(1987,3,31))
def test_date_extraction():
    x=extract('For the week ended February 22 and last year',[],REF)
    assert len(x)==2 and x[0]['value']=='1987-02-16' and x[0]['end']=='1987-02-22'
def test_cleaning():
    assert clean('A &#3; &lt; B')=='A < B'; assert norm('U.S.A.')=='u s a'
def test_rank_metrics():
    r=rank_metrics(['a','b','c'],{'a':2,'b':0,'c':1,'d':1}); assert r['precision@10']==.2 and 0<r['ap@20_pooled']<1 and 0<r['ndcg@10']<1
    assert prf(2,1,1)['f1']==2/3
    assert rank_metrics(['a'],{'a':0})['ndcg@10']==0

def test_query_variants(monkeypatch):
    monkeypatch.setattr(search,'embed_query',lambda t:[0.1]*384)
    a={'text':'oil','time_range':['1987-03-25','1987-03-31'],'place':{'location':{'lat':26.,'lon':52.}}}
    assert 'multi_match' in search.build_query(a,'A')
    for v,flags in [('B',(True,False,False)),('C',(False,True,True)),('D',(True,True,True))]:
        p=search.build_query(a,v)['script_score']['script']['params']; assert (p['semantic'],p['temporal'],p['spatial'])==flags
    a['text']='';p=search.build_query(a,'D')['script_score']['script']['params'];assert not p['semantic'] and not p['lexical']

def test_mapping():
    m=json.loads((ROOT/'mapping.json').read_text());p=m['mappings']['properties'];assert p['content_vector']['dims']==384 and p['georeferences']['type']=='nested' and p['geopoint']['type']=='geo_point'
    assert search.autocomplete('co')==[]

def test_api_contract():
    from fastapi.testclient import TestClient
    from ir.api import app
    c=TestClient(app); assert c.get('/').status_code==200
    assert c.get('/autocomplete?q=co').json()==[]
    assert c.get('/search?variant=Z').status_code==422
    assert c.get('/search?size=0').status_code==422

def test_country_context_without_dependencies():
    from ir.geo import Gazetteer,point
    g=Gazetteer.__new__(Gazetteer);g.cache={};g.aliases={'georgia':'GE','brazil':'BR'};g.countries={'GE':point('Georgia',42,43,'GE'),'BR':point('Brazil',-10,-55,'BR')};g.cities={'salvador':[{'name':'Salvador','latitude':-12.97,'longitude':-38.5,'countrycode':'BR','population':2900000}]}
    assert g.lookup('Georgia',['US'])['country']=='US'
    assert g.lookup('Georgia')['country']=='GE'
    assert g.lookup('Salvador',['BR'])['country']=='BR'
    assert g.lookup('Persian Gulf')['location']=={'lat':26.,'lon':52.}
