import gzip, json, os
IDX='idx'; OUT='online4'
def rvarint(b,i):
    sh=0;v=0
    while True:
        x=b[i]; i+=1; v|=(x&0x7f)<<sh
        if not x&0x80: return v,i
        sh+=7
def fnv1a(s):
    h=0x811C9DC5
    for b in s.encode('utf-8'):
        h^=b; h=(h*0x01000193)&0xFFFFFFFF
    return h
def pack_field(blob, f):
    i=9; n,i=rvarint(blob,i); hdr=json.loads(blob[i:i+n].decode()); i+=n
    for g in ['t','s','r']:
        info=hdr['fields'][g]
        if g==f: return hdr, i, i+info['dict_len'], i+info['dict_len']+info['post_len']
        i=i+info['dict_len']+info['post_len']
    raise SystemExit('no field')
def dict_terms(blob, ds, de):
    j=ds; out={}
    while j<de:
        ln,j=rvarint(blob,j); t=blob[j:j+ln].decode('utf-8','ignore'); j+=ln
        df,j=rvarint(blob,j); off,j=rvarint(blob,j)
        out[t]=(df,off)
    return out
def postings(blob, pbase, off, df, base):
    k=pbase+off; cur=0; out={}
    for _ in range(df):
        d,k=rvarint(blob,k); cur+=d; tf,k=rvarint(blob,k)
        out[base+cur]=tf
    return out
term=None; expected={}; docbase=0
packs=sorted(f for f in os.listdir(IDX) if f.startswith('agg-') and f.endswith('.pack'))
for p in packs:
    raw=gzip.open(os.path.join(IDX,p),'rb').read()
    hdr,ds,de,pend=pack_field(raw,'t')
    terms=dict_terms(raw,ds,de)
    if term is None:
        for t,(df,off) in terms.items():
            if 40<=df<=200 and len(t)>=3 and all('\u0600'<=c<='\u06FF' for c in t):
                term=t; break
    if term in terms:
        df,off=terms[term]
        for d,tf in postings(raw,ds+hdr['fields']['t']['dict_len'],off,df,docbase).items():
            expected[d]=expected.get(d,0)+tf
    docbase+=sum(len(c[3]) for c in hdr['chunks'])
print('term',term,'expected docs',len(expected))
bk=fnv1a(term)%512
blob=gzip.open(f'{OUT}/s/b_{bk}.pack.gz','rb').read()
assert blob[:9]==b'ASFARIDX1'
i=9; n,i=rvarint(blob,i); hdr=json.loads(blob[i:i+n].decode()); i+=n
info=hdr['fields']['t']; ds=i; de=i+info['dict_len']; pbase=de
terms=dict_terms(blob,ds,de)
print('shard',bk,'terms',info['terms'],'has',term in terms)
df,off=terms[term]; got=postings(blob,pbase,off,df,0)
print('shard docs',len(got),'identical',got==expected)
docs=json.load(gzip.open(f'{OUT}/docs.json.gz','rt',encoding='utf-8'))
books=json.load(gzip.open(f'{OUT}/books.json.gz','rt',encoding='utf-8'))
for d in sorted(got)[:5]:
    b,pg=docs[d]
    print('doc',d,'→',books[b]['title'][:38],'| ص',pg,'|',books[b]['library'][:18])
