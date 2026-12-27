"""شواريد أونلاين بصيغة ASFARIDX1 الثنائية: bucket = fnv1a32(term) % 512."""
import gzip, json, os, sys, hashlib, resource
try:
    resource.setrlimit(resource.RLIMIT_NOFILE, (65535, 65535))
except Exception:
    pass

IDX='idx'; TMP='shardtmp4'; OUT='online4'; BUCKETS=512
os.makedirs(TMP, exist_ok=True); os.makedirs(OUT+'/s', exist_ok=True)
MAGIC=b'ASFARIDX1'

def fnv1a(s):
    h=0x811C9DC5
    for b in s.encode('utf-8'):
        h^=b; h=(h*0x01000193)&0xFFFFFFFF
    return h

def varint(n):
    out=bytearray()
    while True:
        b=n&0x7F; n>>=7
        if n: out.append(b|0x80)
        else: out.append(b); return bytes(out)

def rvarint(b,i):
    sh=0; v=0
    while True:
        x=b[i]; i+=1; v|=(x&0x7f)<<sh
        if not x&0x80: return v,i
        sh+=7

OPEN={}; ORDER=[]; MAXOPEN=1000
def handle(bk):
    h=OPEN.get(bk)
    if h is not None: return h
    if len(ORDER)>=MAXOPEN:
        old=ORDER.pop(0); OPEN.pop(old).close()
    p=f'{TMP}/b_{bk}.tsv'
    h=open(p,'a' if os.path.exists(p) else 'w',encoding='utf-8')
    OPEN[bk]=h; ORDER.append(bk); return h

def parse(a,b):
    packs=sorted(f for f in os.listdir(IDX) if f.startswith('agg-') and f.endswith('.pack'))
    sp=f'{TMP}/state.json'
    st=json.load(open(sp)) if os.path.exists(sp) else {'packs_done':[], 'docs':0, 'books':[]}
    for p in packs[a:b]:
        if p in st['packs_done']: continue
        raw=gzip.open(os.path.join(IDX,p),'rb').read()
        i=9; n,i=rvarint(raw,i)
        hdr=json.loads(raw[i:i+n].decode()); i+=n
        bb=len(st['books']); db=st['docs']
        st['books'].extend(hdr['books'])
        docs=[]
        for ch in hdr['chunks']:
            for pg in ch[3]: docs.append([bb+ch[0],pg])
        st['docs']+=len(docs)
        with open(f'{TMP}/docs.jsonl','a') as fh:
            for d in docs: fh.write(f'{d[0]} {d[1]}\n')
        for f in 'tsr':
            info=hdr['fields'][f]; pbase=i+info['dict_len']; pend=pbase+info['post_len']
            j=i; terms=[]
            for _ in range(info['terms']):
                ln,j=rvarint(raw,j); t=raw[j:j+ln].decode('utf-8','ignore'); j+=ln
                df,j=rvarint(raw,j); off,j=rvarint(raw,j)
                terms.append((t,df,off))
            for t,df,off in terms:
                k=pbase+off; cur=0; out=[]
                for _ in range(df):
                    d,k=rvarint(raw,k); cur+=d; tf,k=rvarint(raw,k)
                    out.append(f'{db+cur}:{tf}')
                handle(fnv1a(t)%BUCKETS).write(f'{f}\t{t}\t'+','.join(out)+'\n')
            i=pend
        st['packs_done'].append(p)
        json.dump(st,open(sp,'w'),ensure_ascii=False)
        print('pack',p,'docs',st['docs'],flush=True)
    for h in OPEN.values(): h.close()
    OPEN.clear(); ORDER.clear()

def finalize(a,b):
    shards=[]
    for bk in range(a,b):
        path=f'{TMP}/b_{bk}.tsv'
        if not os.path.exists(path): continue
        acc={'t':{}, 's':{}, 'r':{}}
        with open(path,encoding='utf-8') as fh:
            for line in fh:
                f,t,rest=line.rstrip('\n').split('\t')
                d=acc[f].setdefault(t,{})
                for item in rest.split(','):
                    if not item: continue
                    doc,tf=item.split(':'); doc=int(doc)
                    d[doc]=d.get(doc,0)+int(tf)
        blob=bytearray(MAGIC)
        body=bytearray()
        fields={}
        for f in 'tsr':
            m=acc[f]
            terms=sorted(m)
            dict_b=bytearray(); post_b=bytearray()
            for t in terms:
                d=sorted(m[t].items())
                dict_b+=varint(len(t.encode('utf-8')))+t.encode('utf-8')+varint(len(d))+varint(len(post_b))
                prev=0
                for doc,tf in d:
                    post_b+=varint(doc-prev)+varint(tf); prev=doc
            fields[f]={'terms':len(terms),'dict_len':len(dict_b),'post_len':len(post_b)}
            body+=dict_b+post_b
        hdr={'version':2,'kind':'shard','bucket':bk,'bucket_count':BUCKETS,
             'bucket_fn':'fnv1a32(term_utf8) % 512','books':[],'chunks':[],'doclen':{},
             'fields':fields}
        hj=json.dumps(hdr,ensure_ascii=False,separators=(',',':')).encode()
        blob+=varint(len(hj))+hj+body
        name=f's/b_{bk}.pack.gz'
        with gzip.open(os.path.join(OUT,name),'wb',compresslevel=6) as fh:
            fh.write(bytes(blob))
        data=open(os.path.join(OUT,name),'rb').read()
        shards.append({'name':name,'bucket':bk,'terms':sum(fields[f]['terms'] for f in 'tsr'),
                       'raw_bytes':len(blob),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
        os.remove(path)
    json.dump(shards,open(f'/tmp/shard4_{a}.json','w'),ensure_ascii=False)
    print('finalized',a,b,'shards',len(shards),'bytes',sum(s['bytes'] for s in shards),flush=True)

if sys.argv[1]=='parse': parse(int(sys.argv[2]),int(sys.argv[3]))
elif sys.argv[1]=='finalize': finalize(int(sys.argv[2]),int(sys.argv[3]))
