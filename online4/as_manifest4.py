import gzip, json, os, hashlib
TMP='shardtmp4'; OUT='online4'
st=json.load(open(f'{TMP}/state.json'))
books=st['books']
urls={}
m=json.load(open('manifest.json'))
for b in m['books']: urls[b['id']]=b.get('url','')
out_books=[]
for b in books:
    bid=str(b.get('id','')); short=bid.split('----')[-1]
    out_books.append({'id':bid,'title':b.get('title',''),'library':b.get('library',''),'pages':b.get('pages',0),'url':urls.get(short,'')})
with gzip.open(f'{OUT}/books.json.gz','wt',encoding='utf-8') as fh:
    json.dump(out_books, fh, ensure_ascii=False, separators=(',',':'))
docs=[]
with open(f'{TMP}/docs.jsonl') as fh:
    for line in fh:
        a,pg=line.split(); docs.append([int(a),int(pg)])
with gzip.open(f'{OUT}/docs.json.gz','wt',encoding='utf-8') as fh:
    json.dump(docs, fh, ensure_ascii=False, separators=(',',':'))
def info(p):
    d=open(p,'rb').read(); return {'bytes':len(d),'sha256':hashlib.sha256(d).hexdigest()}
shards=[]
for n in range(512):
    p=f'{OUT}/s/b_{n}.pack.gz'
    if os.path.exists(p): shards.append({'name':f's/b_{n}.pack.gz','bucket':n,**info(p)})
man={'schema':1,'kind':'asfar-online-index','format':'ASFARIDX1-shard',
     'bucket_count':512,'bucket_fn':'fnv1a32(term_utf8) % 512','fields':['t','s','r'],
     'books':len(out_books),'docs':len(docs),
     'shards':shards,'books_file':{'name':'books.json.gz',**info(f'{OUT}/books.json.gz')},
     'docs_file':{'name':'docs.json.gz',**info(f'{OUT}/docs.json.gz')}}
json.dump(man,open(f'{OUT}/manifest.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
tot=sum(s['bytes'] for s in shards)
print('books',len(out_books),'docs',len(docs),'shards',len(shards),'total_shards',tot,
      'avg',tot//len(shards),'max',max(s['bytes'] for s in shards),
      'docs_file',man['docs_file']['bytes'],'books_file',man['books_file']['bytes'],
      'urls',sum(1 for b in out_books if b['url']))
